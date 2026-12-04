"""Visual policy editing with atomic writes and optimistic concurrency.

The visual editor renders the whole policy file from validated project tables.
It refuses to rewrite a file that still has validation issues, because rewriting
would silently drop entries the parser could not understand.
"""

from __future__ import annotations

import difflib
import json
import os
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .audit import AuditLog
from .models import PolicyDraft, PolicyUpdateRequest
from .policy import (
    PolicyDocument,
    PolicyIssue,
    ProjectPolicy,
    parse_policies_bytes,
    parse_policies_text,
    parse_project,
)

_HEADER = (
    "# Harness 数据出机策略（UI 保存于 {saved_at}）。",
    "# 手工编辑同样有效；UI 保存前会校验整个文件并要求指纹一致。",
)


@dataclass(frozen=True)
class PolicyEditPreview:
    valid: bool
    toml: str
    diff: str
    issues: tuple[str, ...]
    fingerprint: str


class PolicyEditError(Exception):
    def __init__(self, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _toml_array(values: tuple[str, ...]) -> str:
    return "[" + ", ".join(_toml_string(item) for item in values) + "]"


def render_policies(policies: tuple[ProjectPolicy, ...], *, saved_at: str) -> str:
    lines: list[str] = [line.format(saved_at=saved_at) for line in _HEADER]
    lines.append("")
    for policy in policies:
        lines.append(f"[projects.{_toml_string(policy.project)}]")
        lines.append(f"mode = {_toml_string(policy.mode)}")
        if policy.mode == "cloud_allowed":
            lines.append(f"allowed_models = {_toml_array(policy.allowed_models)}")
            lines.append(f"allowed_data = {_toml_array(policy.allowed_data)}")
            lines.append(f"authorized_by = {_toml_string(policy.authorized_by)}")
            lines.append(f"authorized_at = {_toml_string(policy.authorized_at)}")
        if policy.notes:
            lines.append(f"notes = {_toml_string(policy.notes)}")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def _draft_table(draft: PolicyDraft) -> dict[str, object]:
    table: dict[str, object] = {"mode": draft.mode}
    if draft.notes:
        table["notes"] = draft.notes
    if draft.mode == "cloud_allowed" or (
        draft.allowed_models
        or draft.allowed_data
        or draft.authorized_by
        or draft.authorized_at
    ):
        table["allowed_models"] = list(draft.allowed_models)
        table["allowed_data"] = list(draft.allowed_data)
        table["authorized_by"] = draft.authorized_by
        table["authorized_at"] = draft.authorized_at
    return table


def _issue_messages(issues: tuple[PolicyIssue, ...]) -> tuple[str, ...]:
    return tuple(
        f"{issue.project}：{issue.message}" if issue.project else issue.message
        for issue in issues
    )


def _diff(before: str, after: str) -> str:
    if before == after:
        return ""
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile="policies.toml（当前）",
            tofile="policies.toml（保存后）",
        )
    )


def _read_current(path: Path) -> tuple[bytes, PolicyDocument]:
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return b"", parse_policies_bytes(path, b"", exists=False)
    except OSError as exc:
        message = f"无法读取策略文件：{exc.strerror or type(exc).__name__}"
        document = PolicyDocument(
            path=path,
            exists=True,
            fingerprint="",
            policies={},
            issues=(PolicyIssue(project="", message=message),),
        )
        return b"", document
    return raw, parse_policies_bytes(path, raw)


class PolicyEditor:
    def __init__(self, policy_path: Path, audit_path: Path) -> None:
        self.policy_path = policy_path
        self.audit = AuditLog(audit_path)
        self._lock = threading.Lock()

    def preview(self, draft: PolicyDraft) -> PolicyEditPreview:
        raw, document = _read_current(self.policy_path)
        if document.issues:
            return PolicyEditPreview(
                valid=False,
                toml="",
                diff="",
                issues=(
                    "现有策略文件存在校验问题，为避免覆盖未知内容，必须先手工修复。",
                    *_issue_messages(document.issues),
                ),
                fingerprint=document.fingerprint,
            )
        policy, project_issues = parse_project(draft.project, _draft_table(draft))
        if policy is None:
            return PolicyEditPreview(
                valid=False,
                toml="",
                diff="",
                issues=tuple(issue.message for issue in project_issues),
                fingerprint=document.fingerprint,
            )
        updated = dict(document.policies)
        updated[policy.project] = policy
        text = render_policies(
            tuple(updated.values()),
            saved_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        parsed = parse_policies_text(self.policy_path, text)
        if parsed.issues or parsed.policies != updated:
            return PolicyEditPreview(
                valid=False,
                toml="",
                diff="",
                issues=("生成的 TOML 未通过内部校验，已拒绝预览。",),
                fingerprint=document.fingerprint,
            )
        before = raw.decode("utf-8", errors="replace") if document.exists else ""
        return PolicyEditPreview(
            valid=True,
            toml=text,
            diff=_diff(before, text),
            issues=(),
            fingerprint=document.fingerprint,
        )

    def save(
        self,
        request: PolicyUpdateRequest,
    ) -> tuple[PolicyDocument, str | None, str]:
        with self._lock:
            raw, document = _read_current(self.policy_path)
            current = document.fingerprint if document.exists else ""
            if current != request.expected_fingerprint:
                raise PolicyEditError(
                    "策略文件已被外部修改，请刷新后重新预览再保存。",
                    http_status=409,
                )
            if document.issues:
                detail = "；".join(_issue_messages(document.issues))
                raise PolicyEditError(
                    "现有策略文件存在校验问题，为避免覆盖未知内容，必须先手工修复。"
                    f"详情：{detail}",
                    http_status=409,
                )
            policy, project_issues = parse_project(
                request.project,
                _draft_table(request),
            )
            if policy is None:
                raise PolicyEditError(
                    "；".join(issue.message for issue in project_issues),
                    http_status=422,
                )
            updated = dict(document.policies)
            updated[policy.project] = policy
            text = render_policies(
                tuple(updated.values()),
                saved_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
            parsed = parse_policies_text(self.policy_path, text)
            if parsed.issues or parsed.policies != updated:
                raise PolicyEditError(
                    "生成的 TOML 未通过内部校验，已拒绝保存。",
                    http_status=500,
                )
            before = raw.decode("utf-8", errors="replace") if document.exists else ""
            backup = self._write_backup(raw) if document.exists else None
            self._atomic_write(text.encode("utf-8"))
            try:
                self.audit.append(
                    "policy.updated",
                    source="ui",
                    project=policy.project,
                    mode=policy.mode,
                    policy_fingerprint_before=current,
                    policy_fingerprint_after=parsed.fingerprint,
                    backup=backup.name if backup is not None else None,
                )
            except (OSError, TypeError, ValueError) as exc:
                self._rollback(raw if document.exists else None)
                raise PolicyEditError(
                    f"审计写入失败，已回滚策略文件：{str(exc)[:200]}",
                    http_status=500,
                ) from exc
            return parsed, backup.name if backup is not None else None, _diff(
                before,
                text,
            )

    def _write_backup(self, raw: bytes) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        candidate = self.policy_path.with_name(f"{self.policy_path.name}.{stamp}.bak")
        counter = 1
        while candidate.exists():
            candidate = self.policy_path.with_name(
                f"{self.policy_path.name}.{stamp}-{counter}.bak"
            )
            counter += 1
        candidate.write_bytes(raw)
        return candidate

    def _atomic_write(self, data: bytes) -> None:
        self.policy_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.policy_path.with_name(
            f".{self.policy_path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        try:
            with tmp.open("wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.policy_path)
        finally:
            tmp.unlink(missing_ok=True)

    def _rollback(self, old: bytes | None) -> None:
        if old is None:
            self.policy_path.unlink(missing_ok=True)
            return
        self._atomic_write(old)
