"""OpenAI-compatible model calls with a mandatory egress gate.

Only the request/response metadata is written to the run event log; prompt and
completion text stay in memory and in the local UI response. The API key is
read from the OS credential store at call time and is never persisted, logged,
audited, or returned.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

import httpx

from .credentials import CredentialError, CredentialStore
from .events import EventLog
from .models import (
    EventIn,
    ModelChatRequest,
    ModelChatResult,
    ModelProbeResult,
    ModelUsage,
)
from .policy import CloudEgressGate, DataClass, EgressDecision
from .store import RunStore


@dataclass(frozen=True)
class ProviderSpec:
    """A known OpenAI-compatible endpoint."""

    name: str
    base_url: str
    chat_path: str = "/chat/completions"
    models_path: str = "/models"


PROVIDERS: Mapping[str, ProviderSpec] = {
    "deepseek": ProviderSpec(name="deepseek", base_url="https://api.deepseek.com"),
    "openai": ProviderSpec(name="openai", base_url="https://api.openai.com/v1"),
}


class ModelAdapterError(RuntimeError):
    """A safe, user-facing adapter failure with HTTP mapping metadata."""

    def __init__(
        self,
        message: str,
        *,
        stage: str,
        http_status: int = 502,
        status_code: int | None = None,
        error_type: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.stage = stage
        self.http_status = http_status
        self.status_code = status_code
        self.error_type = error_type


class UnknownProviderError(ModelAdapterError):
    def __init__(self, provider: str) -> None:
        super().__init__(
            f"不支持的 provider：{provider!r}；当前仅支持 deepseek 与 openai。",
            stage="request",
            http_status=400,
            error_type="unknown_provider",
        )


class ModelEgressDeniedError(RuntimeError):
    """Raised after the gate wrote an audit record and denied the call."""

    def __init__(self, decision: EgressDecision) -> None:
        super().__init__(decision.detail or "cloud egress denied")
        self.decision = decision


@dataclass(frozen=True)
class ChatCompletion:
    content: str
    response_model: str
    request_id: str
    finish_reason: str
    usage: ModelUsage
    latency_ms: int


def get_provider(name: str) -> ProviderSpec:
    spec = PROVIDERS.get(name)
    if spec is None:
        raise UnknownProviderError(name)
    return spec


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.monotonic() - started) * 1000))


def _optional_int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _json_object(response: httpx.Response, *, stage: str) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError as exc:
        raise ModelAdapterError(
            "上游响应不是 JSON。",
            stage=stage,
            error_type="invalid_json",
        ) from exc
    if not isinstance(data, dict):
        raise ModelAdapterError(
            "上游响应格式不符合 OpenAI 兼容格式。",
            stage=stage,
            error_type="invalid_response",
        )
    return cast(dict[str, Any], data)


def _provider_error(response: httpx.Response) -> tuple[str, str]:
    """Extract a bounded provider error without headers or request secrets."""
    error_type = ""
    message = ""
    try:
        data = response.json()
    except ValueError:
        data = None
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            kind = error.get("type")
            if isinstance(kind, str):
                error_type = kind[:100]
            text = error.get("message")
            if isinstance(text, str):
                message = text
        if not message:
            text = data.get("message")
            if isinstance(text, str):
                message = text
    if not message:
        message = response.text.strip()[:300]
    message = " ".join(message.split())[:300] or "无错误详情"
    return error_type or "upstream_error", message


def _model_ids(response: httpx.Response) -> list[str]:
    data = _json_object(response, stage="probe")
    items = data.get("data")
    if not isinstance(items, list):
        raise ModelAdapterError(
            "模型列表格式不符合 OpenAI 兼容格式。",
            stage="probe",
            error_type="invalid_response",
        )
    model_ids: list[str] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ModelAdapterError(
                f"模型列表第 {index} 项不是对象。",
                stage="probe",
                error_type="invalid_response",
            )
        model_id = item.get("id")
        if not isinstance(model_id, str) or not model_id:
            raise ModelAdapterError(
                f"模型列表第 {index} 项缺少 id。",
                stage="probe",
                error_type="invalid_response",
            )
        model_ids.append(model_id)
    if not model_ids:
        raise ModelAdapterError(
            "模型列表为空。",
            stage="probe",
            error_type="empty_model_list",
        )
    return sorted(dict.fromkeys(model_ids))


class ModelAdapter:
    """HTTP layer for DeepSeek and OpenAI-compatible endpoints."""

    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        self._transport = transport
        self._timeout_seconds = timeout_seconds

    def _client(self) -> httpx.Client:
        # Direct egress only. Reading proxy variables can fail before any
        # request (httpx 0.29 rejects bracketed IPv6 NO_PROXY entries such as
        # "[::1]"), and silent env proxies would bypass the project policy
        # picture. Proxy support stays an explicit future feature.
        return httpx.Client(
            transport=self._transport,
            timeout=httpx.Timeout(self._timeout_seconds, connect=10.0),
            trust_env=False,
        )

    @staticmethod
    def _headers(key: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def probe(self, spec: ProviderSpec, key: str) -> tuple[list[str], int]:
        started = time.monotonic()
        try:
            with self._client() as client:
                response = client.get(
                    f"{spec.base_url}{spec.models_path}",
                    headers=self._headers(key),
                )
        except httpx.TimeoutException as exc:
            raise ModelAdapterError(
                "探测模型列表超时。",
                stage="probe",
                http_status=504,
                error_type="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelAdapterError(
                "无法连接模型服务。",
                stage="probe",
                error_type=type(exc).__name__,
            ) from exc

        latency_ms = _elapsed_ms(started)
        if response.status_code >= 400:
            error_type, message = _provider_error(response)
            raise ModelAdapterError(
                f"上游返回 HTTP {response.status_code}：{message}",
                stage="probe",
                status_code=response.status_code,
                error_type=error_type,
            )
        return _model_ids(response), latency_ms

    def chat(
        self,
        spec: ProviderSpec,
        key: str,
        request: ModelChatRequest,
    ) -> ChatCompletion:
        payload: dict[str, Any] = {
            "model": request.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "stream": False,
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens

        started = time.monotonic()
        try:
            with self._client() as client:
                response = client.post(
                    f"{spec.base_url}{spec.chat_path}",
                    headers=self._headers(key),
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise ModelAdapterError(
                "上游模型请求超时。",
                stage="request",
                http_status=504,
                error_type="timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelAdapterError(
                "无法连接模型服务。",
                stage="request",
                error_type=type(exc).__name__,
            ) from exc

        latency_ms = _elapsed_ms(started)
        if response.status_code >= 400:
            error_type, message = _provider_error(response)
            raise ModelAdapterError(
                f"上游返回 HTTP {response.status_code}：{message}",
                stage="request",
                status_code=response.status_code,
                error_type=error_type,
            )
        return self._parse_completion(response, fallback_model=request.model, latency_ms=latency_ms)

    @staticmethod
    def _parse_completion(
        response: httpx.Response,
        *,
        fallback_model: str,
        latency_ms: int,
    ) -> ChatCompletion:
        data = _json_object(response, stage="response")
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ModelAdapterError(
                "上游响应缺少 choices。",
                stage="response",
                error_type="invalid_response",
            )
        first = choices[0]
        if not isinstance(first, dict):
            raise ModelAdapterError(
                "上游响应 choices 格式不符。",
                stage="response",
                error_type="invalid_response",
            )
        message = first.get("message")
        if not isinstance(message, dict):
            raise ModelAdapterError(
                "上游响应缺少 message。",
                stage="response",
                error_type="invalid_response",
            )
        content = message.get("content")
        if not isinstance(content, str):
            raise ModelAdapterError(
                "上游响应缺少文本内容。",
                stage="response",
                error_type="invalid_response",
            )

        response_model = data.get("model")
        if not isinstance(response_model, str) or not response_model:
            response_model = fallback_model
        request_id = data.get("id")
        if not isinstance(request_id, str) or not request_id:
            request_id = response.headers.get("x-request-id", "")
        finish_reason = first.get("finish_reason")
        if not isinstance(finish_reason, str):
            finish_reason = ""

        usage_data = data.get("usage")
        usage = ModelUsage()
        if isinstance(usage_data, dict):
            usage = ModelUsage(
                prompt_tokens=_optional_int(usage_data.get("prompt_tokens")),
                completion_tokens=_optional_int(usage_data.get("completion_tokens")),
                total_tokens=_optional_int(usage_data.get("total_tokens")),
            )

        return ChatCompletion(
            content=content,
            response_model=response_model,
            request_id=request_id,
            finish_reason=finish_reason,
            usage=usage,
            latency_ms=latency_ms,
        )


class ModelGateway:
    """Policy, credential, adapter, and audit orchestration for one call."""

    def __init__(
        self,
        store: RunStore,
        events: EventLog,
        credentials: CredentialStore,
        gate: CloudEgressGate,
        adapter: ModelAdapter,
    ) -> None:
        self.store = store
        self.events = events
        self.credentials = credentials
        self.gate = gate
        self.adapter = adapter

    def probe(self, provider: str, profile: str) -> ModelProbeResult:
        spec = get_provider(provider)
        started = time.monotonic()
        try:
            key = self.credentials.get_secret(provider, profile)
            models, latency_ms = self.adapter.probe(spec, key)
        except (CredentialError, ModelAdapterError) as exc:
            with contextlib.suppress(OSError):
                self._audit_probe(
                    provider,
                    profile,
                    spec,
                    result="error",
                    latency_ms=_elapsed_ms(started),
                    error_type=type(exc).__name__,
                    detail=str(exc),
                    status_code=getattr(exc, "status_code", None),
                )
            raise

        try:
            self._audit_probe(
                provider,
                profile,
                spec,
                result="ok",
                latency_ms=latency_ms,
                model_count=len(models),
            )
        except OSError as exc:
            raise ModelAdapterError(
                f"模型探测成功，但审计日志写入失败：{exc.strerror or type(exc).__name__}",
                stage="audit",
                http_status=500,
                error_type="audit_write_failed",
            ) from exc

        return ModelProbeResult(
            provider=provider,
            base_url=spec.base_url,
            models=models,
            latency_ms=latency_ms,
        )

    def chat(self, run_id: str, request: ModelChatRequest) -> ModelChatResult:
        spec = get_provider(request.provider)
        run = self.store.get_run(run_id)
        if run is None:
            raise ModelAdapterError(
                "任务不存在。",
                stage="request",
                http_status=404,
                error_type="run_not_found",
            )
        project = (run.project or "").strip()
        if not project:
            raise ModelAdapterError(
                "任务未设置项目，无法执行数据出机检查。",
                stage="policy",
                http_status=422,
                error_type="project_missing",
            )

        # The prompt is always part of the payload, so it is always checked
        # even when a caller omits it from the declared labels.
        classes = tuple(dict.fromkeys([*request.data_classes, "prompt"]))
        decision = self.gate.check(project, request.model, classes)
        if not decision.allowed:
            raise ModelEgressDeniedError(decision)

        started = time.monotonic()
        self.events.append(
            run_id,
            EventIn(
                type="model.requested",
                payload={
                    "provider": request.provider,
                    "profile": request.profile,
                    "model": request.model,
                    "data_classes": list(decision.data_classes),
                    "policy_fingerprint": decision.policy_fingerprint,
                    "prompt_chars": len(request.prompt),
                    "parameters": {
                        key: value
                        for key, value in (
                            ("temperature", request.temperature),
                            ("max_tokens", request.max_tokens),
                        )
                        if value is not None
                    },
                },
            ),
        )

        try:
            key = self.credentials.get_secret(request.provider, request.profile)
        except CredentialError as exc:
            self._record_failure(
                run_id,
                request,
                decision,
                started,
                stage="credential",
                error_type=type(exc).__name__,
                detail=str(exc),
            )
            raise

        try:
            completion = self.adapter.chat(spec, key, request)
        except ModelAdapterError as exc:
            self._record_failure(
                run_id,
                request,
                decision,
                started,
                stage=exc.stage,
                error_type=exc.error_type or type(exc).__name__,
                detail=exc.message,
                status_code=exc.status_code,
            )
            raise

        result = ModelChatResult(
            run_id=run_id,
            provider=request.provider,
            profile=request.profile,
            model=request.model,
            response_model=completion.response_model,
            request_id=completion.request_id,
            content=completion.content,
            finish_reason=completion.finish_reason,
            usage=completion.usage,
            latency_ms=completion.latency_ms,
            data_classes=[cast(DataClass, item) for item in decision.data_classes],
            policy_fingerprint=decision.policy_fingerprint,
        )
        self.events.append(
            run_id,
            EventIn(
                type="model.responded",
                payload={
                    "provider": request.provider,
                    "profile": request.profile,
                    "model": request.model,
                    "response_model": completion.response_model,
                    "request_id": completion.request_id,
                    "finish_reason": completion.finish_reason,
                    "usage": completion.usage.model_dump(),
                    "latency_ms": completion.latency_ms,
                    "response_chars": len(completion.content),
                },
            ),
        )
        return result

    def _audit_probe(
        self,
        provider: str,
        profile: str,
        spec: ProviderSpec,
        *,
        result: str,
        latency_ms: int,
        model_count: int = 0,
        error_type: str = "",
        detail: str = "",
        status_code: int | None = None,
    ) -> None:
        self.gate.audit.append(
            "model.probe",
            provider=provider,
            profile=profile,
            base_url=spec.base_url,
            result=result,
            model_count=model_count,
            latency_ms=latency_ms,
            error_type=error_type,
            detail=detail[:300],
            status_code=status_code,
        )

    def _record_failure(
        self,
        run_id: str,
        request: ModelChatRequest,
        decision: EgressDecision,
        started: float,
        *,
        stage: str,
        error_type: str,
        detail: str,
        status_code: int | None = None,
    ) -> None:
        self.events.append(
            run_id,
            EventIn(
                type="model.failed",
                payload={
                    "provider": request.provider,
                    "profile": request.profile,
                    "model": request.model,
                    "stage": stage,
                    "error_type": error_type,
                    "detail": detail[:500],
                    "status_code": status_code,
                    "latency_ms": _elapsed_ms(started),
                    "policy_fingerprint": decision.policy_fingerprint,
                },
            ),
        )
