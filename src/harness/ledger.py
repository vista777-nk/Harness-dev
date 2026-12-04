"""Derived token and latency ledger projected from append-only run events.

The event log remains the source of truth. This module pairs each
``model.requested`` with its terminal ``model.responded``/``model.failed``
event, attributes the call to the tool proposed in the same agent step, and
never estimates tokens when a provider omits usage.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .config import utc_now
from .events import EventLog, EventLogError
from .models import (
    Event,
    Run,
    UsageBucket,
    UsageEntry,
    UsageLedger,
    UsageOutcome,
)
from .policy import DataClass
from .store import RunStore

_PRIMARY_ORDER: tuple[str, ...] = (
    "code",
    "logs",
    "screenshots",
    "memory",
    "artifacts",
    "metrics",
    "metadata",
    "prompt",
)


@dataclass
class _PendingCall:
    run: Run
    event: Event
    loop_id: str
    step: int
    provider: str
    model: str
    data_classes: list[str]


@dataclass
class _Accumulator:
    calls: int = 0
    known_usage_calls: int = 0
    unknown_usage_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    failures: int = 0
    unresolved: int = 0
    latency_ms: int = 0


def _as_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return max(0, value)


def _as_str(value: object) -> str:
    return value if isinstance(value, str) else ""


def _primary_data_class(classes: list[str]) -> str:
    for candidate in _PRIMARY_ORDER:
        if candidate in classes:
            return candidate
    return classes[0] if classes else ""


def _read_data_classes(payload: dict[str, Any], issues: list[str]) -> list[str]:
    raw = payload.get("data_classes")
    if not isinstance(raw, list):
        issues.append("model.requested 缺少 data_classes，数据类别无法归类。")
        return []
    result: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            issues.append("model.requested 的 data_classes 含非字符串项。")
            continue
        if item not in result:
            result.append(item)
    return result


def _finish_pending(
    pending: _PendingCall,
    terminal: Event | None,
    *,
    outcome: UsageOutcome,
    tool_by_step: dict[tuple[str, int], str],
    issues: list[str],
) -> UsageEntry:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms = 0
    error_type = ""
    stage = ""
    if terminal is not None:
        latency_ms = _as_int(terminal.payload.get("latency_ms")) or 0
        if outcome == "ok":
            raw_usage = terminal.payload.get("usage")
            if isinstance(raw_usage, dict):
                prompt_tokens = _as_int(raw_usage.get("prompt_tokens"))
                completion_tokens = _as_int(raw_usage.get("completion_tokens"))
                total_tokens = _as_int(raw_usage.get("total_tokens"))
            else:
                issues.append(
                    f"model.responded 缺少 usage（run {pending.run.id}）。"
                )
            if total_tokens is None and (
                prompt_tokens is not None and completion_tokens is not None
            ):
                total_tokens = prompt_tokens + completion_tokens
        else:
            error_type = _as_str(terminal.payload.get("error_type"))
            stage = _as_str(terminal.payload.get("stage"))
    usage_unknown = total_tokens is None
    if usage_unknown and outcome == "unresolved":
        issues.append(
            f"model.requested 没有对应结果（run {pending.run.id}，"
            f"loop {pending.loop_id or '—'}）。"
        )
    tool = tool_by_step.get((pending.loop_id, pending.step), "")
    return UsageEntry(
        run_id=pending.run.id,
        run_title=pending.run.title,
        project=pending.run.project or "",
        loop_id=pending.loop_id,
        step=pending.step,
        provider=pending.provider,
        model=pending.model,
        tool=tool,
        data_classes=list(pending.data_classes),
        primary_data_class=_primary_data_class(pending.data_classes),
        outcome=outcome,
        error_type=error_type,
        stage=stage,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        usage_unknown=usage_unknown,
        latency_ms=latency_ms,
        requested_at=pending.event.ts,
    )


def _entries_for_run(
    run: Run,
    events: list[Event],
    issues: list[str],
) -> list[UsageEntry]:
    tool_by_step: dict[tuple[str, int], str] = {}
    for event in events:
        if event.type != "agent.tool_proposed":
            continue
        loop_id = _as_str(event.payload.get("loop_id"))
        step = _as_int(event.payload.get("step")) or 0
        tool = _as_str(event.payload.get("tool"))
        if loop_id and step > 0 and tool:
            tool_by_step[(loop_id, step)] = tool

    entries: list[UsageEntry] = []
    pending: _PendingCall | None = None
    current_loop = ""
    current_step = 0
    for event in events:
        if event.type == "agent.step_requested":
            current_loop = _as_str(event.payload.get("loop_id"))
            current_step = _as_int(event.payload.get("step")) or 0
            continue
        if event.type == "model.requested":
            if pending is not None:
                entries.append(
                    _finish_pending(
                        pending,
                        None,
                        outcome="unresolved",
                        tool_by_step=tool_by_step,
                        issues=issues,
                    )
                )
            pending = _PendingCall(
                run=run,
                event=event,
                loop_id=_as_str(event.payload.get("loop_id")) or current_loop,
                step=_as_int(event.payload.get("step")) or current_step,
                provider=_as_str(event.payload.get("provider")),
                model=_as_str(event.payload.get("model")) or (run.model or ""),
                data_classes=_read_data_classes(event.payload, issues),
            )
            continue
        if event.type not in {"model.responded", "model.failed"}:
            continue
        if pending is None:
            issues.append(
                f"{event.type} 没有对应的 model.requested（run {run.id}）。"
            )
            continue
        outcome: UsageOutcome = "ok" if event.type == "model.responded" else "failed"
        entries.append(
            _finish_pending(
                pending,
                event,
                outcome=outcome,
                tool_by_step=tool_by_step,
                issues=issues,
            )
        )
        pending = None

    if pending is not None:
        entries.append(
            _finish_pending(
                pending,
                None,
                outcome="unresolved",
                tool_by_step=tool_by_step,
                issues=issues,
            )
        )
    return entries


def _add(bucket: _Accumulator, entry: UsageEntry) -> None:
    bucket.calls += 1
    if entry.total_tokens is None:
        bucket.unknown_usage_calls += 1
    else:
        bucket.known_usage_calls += 1
        bucket.total_tokens += entry.total_tokens
        bucket.prompt_tokens += entry.prompt_tokens or 0
        bucket.completion_tokens += entry.completion_tokens or 0
    if entry.outcome == "failed":
        bucket.failures += 1
    elif entry.outcome == "unresolved":
        bucket.unresolved += 1
    bucket.latency_ms += entry.latency_ms


def _buckets(
    entries: list[UsageEntry],
    key_of: Callable[[UsageEntry], str],
    label_of: Callable[[UsageEntry], str],
) -> list[UsageBucket]:
    accumulators: dict[str, _Accumulator] = {}
    labels: dict[str, str] = {}
    for entry in entries:
        key = key_of(entry)
        accumulator = accumulators.setdefault(key, _Accumulator())
        _add(accumulator, entry)
        labels.setdefault(key, label_of(entry))
    result = [
        UsageBucket(
            key=key,
            label=labels[key],
            calls=value.calls,
            known_usage_calls=value.known_usage_calls,
            unknown_usage_calls=value.unknown_usage_calls,
            prompt_tokens=value.prompt_tokens,
            completion_tokens=value.completion_tokens,
            total_tokens=value.total_tokens,
            failures=value.failures,
            unresolved=value.unresolved,
            latency_ms=value.latency_ms,
        )
        for key, value in accumulators.items()
    ]
    result.sort(key=lambda bucket: (-bucket.total_tokens, -bucket.calls, bucket.key))
    return result


class UsageLedgerService:
    """Build a read-only ledger projection from runs and their event logs."""

    def __init__(self, runs: RunStore, events: EventLog) -> None:
        self.runs = runs
        self.events = events

    def build(
        self,
        *,
        project: str | None = None,
        run_id: str | None = None,
        model: str | None = None,
        tool: str | None = None,
        data_class: DataClass | None = None,
        run_limit: int = 100,
    ) -> UsageLedger:
        limit = max(1, min(run_limit, 500))
        total_runs = self.runs.count_runs()
        runs = self.runs.list_runs(limit)
        truncated = total_runs > len(runs)
        issues: list[str] = []
        entries: list[UsageEntry] = []
        for run in runs:
            try:
                events = self.events.read(run.id)
            except EventLogError as exc:
                issues.append(f"任务 {run.id} 事件读取失败：{exc}")
                continue
            entries.extend(_entries_for_run(run, events, issues))

        if project is not None:
            entries = [entry for entry in entries if entry.project == project]
        if run_id is not None:
            entries = [entry for entry in entries if entry.run_id == run_id]
        if model is not None:
            entries = [entry for entry in entries if entry.model == model]
        if tool is not None:
            entries = [entry for entry in entries if entry.tool == tool]
        if data_class is not None:
            entries = [
                entry
                for entry in entries
                if entry.primary_data_class == data_class
            ]

        overall = _Accumulator()
        for entry in entries:
            _add(overall, entry)
        total_runs_scanned = len(runs)
        return UsageLedger(
            generated_at=utc_now(),
            incomplete=(
                overall.unknown_usage_calls > 0
                or overall.unresolved > 0
                or (bool(entries) and bool(issues))
                or truncated
            ),
            scanned_runs=total_runs_scanned,
            run_limit=limit,
            truncated=truncated,
            calls=overall.calls,
            known_usage_calls=overall.known_usage_calls,
            unknown_usage_calls=overall.unknown_usage_calls,
            failures=overall.failures,
            unresolved=overall.unresolved,
            prompt_tokens=overall.prompt_tokens,
            completion_tokens=overall.completion_tokens,
            total_tokens=overall.total_tokens,
            latency_ms=overall.latency_ms,
            issues=issues,
            entries=entries,
            by_project=_buckets(
                entries,
                lambda entry: entry.project,
                lambda entry: entry.project or "未设置项目",
            ),
            by_run=_buckets(
                entries,
                lambda entry: entry.run_id,
                lambda entry: entry.run_title,
            ),
            by_model=_buckets(
                entries,
                lambda entry: entry.model,
                lambda entry: entry.model or "未记录模型",
            ),
            by_tool=_buckets(
                entries,
                lambda entry: entry.tool,
                lambda entry: entry.tool or "无工具/最终回答",
            ),
            by_data_class=_buckets(
                entries,
                lambda entry: entry.primary_data_class,
                lambda entry: entry.primary_data_class or "未声明",
            ),
        )
