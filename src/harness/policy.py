"""Project-level cloud egress policy and the mandatory pre-send gate.

Policies are read from a user-maintained TOML file. Missing entries, local-only
projects, unknown data classes, malformed configuration, and audit failures all
fail closed. The gate only sees data-class labels, never the content that a
future model adapter intends to send.
"""

from __future__ import annotations

import hashlib
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Literal

from .audit import AuditLog

DataClass = Literal[
    "prompt",
    "metadata",
    "code",
    "logs",
    "screenshots",
    "memory",
    "metrics",
    "artifacts",
]
PolicyMode = Literal["local_only", "cloud_allowed"]

DATA_CLASS_ORDER: tuple[DataClass, ...] = (
    "prompt",
    "metadata",
    "code",
    "logs",
    "screenshots",
    "memory",
    "metrics",
    "artifacts",
)
DATA_CLASSES = frozenset(DATA_CLASS_ORDER)
_POLICY_FIELDS = {
    "mode",
    "allowed_models",
    "allowed_data",
    "authorized_by",
    "authorized_at",
    "notes",
}
_CLOUD_ONLY_FIELDS = {"allowed_models", "allowed_data", "authorized_by", "authorized_at"}
_FINGERPRINT_LENGTH = 12


@dataclass(frozen=True)
class PolicyIssue:
    """A configuration problem; an empty project means the whole file."""

    project: str
    message: str


@dataclass(frozen=True)
class ProjectPolicy:
    project: str
    mode: PolicyMode
    allowed_models: tuple[str, ...]
    allowed_data: tuple[DataClass, ...]
    authorized_by: str
    authorized_at: str
    notes: str


@dataclass(frozen=True)
class PolicyDocument:
    path: Path
    exists: bool
    fingerprint: str
    policies: Mapping[str, ProjectPolicy]
    issues: tuple[PolicyIssue, ...]

    def file_issues(self) -> tuple[PolicyIssue, ...]:
        return tuple(issue for issue in self.issues if not issue.project)

    def project_issues(self, project: str) -> tuple[PolicyIssue, ...]:
        return tuple(issue for issue in self.issues if issue.project == project)


@dataclass(frozen=True)
class EgressDecision:
    allowed: bool
    project: str
    model: str
    data_classes: tuple[str, ...]
    mode: str
    reasons: tuple[str, ...]
    detail: str
    policy_fingerprint: str


def _issue(project: str, message: str) -> PolicyIssue:
    return PolicyIssue(project=project, message=message)


def _valid_text(value: str, *, label: str, maximum: int) -> str | None:
    if not value:
        return f"{label}不能为空"
    if len(value) > maximum:
        return f"{label}长度不能超过 {maximum}"
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return f"{label}不能包含控制字符"
    return None


def _string_list(
    table: Mapping[str, object],
    field: str,
    *,
    issues: list[str],
    maximum_items: int,
    maximum_length: int,
) -> tuple[str, ...]:
    value = table.get(field)
    if not isinstance(value, list):
        issues.append(f"{field} 必须是字符串数组")
        return ()
    if not value:
        issues.append(f"{field} 至少需要一项")
        return ()
    if len(value) > maximum_items:
        issues.append(f"{field} 最多 {maximum_items} 项")
        return ()
    result: list[str] = []
    for index, item in enumerate(value, start=1):
        if not isinstance(item, str):
            issues.append(f"{field} 第 {index} 项必须是字符串")
            continue
        problem = _valid_text(item, label=f"{field} 第 {index} 项", maximum=maximum_length)
        if problem is not None:
            issues.append(problem)
            continue
        if item in result:
            issues.append(f"{field} 包含重复项：{item}")
            continue
        result.append(item)
    return tuple(result)


def _required_text(
    table: Mapping[str, object],
    field: str,
    *,
    issues: list[str],
    maximum: int,
) -> str:
    value = table.get(field)
    if not isinstance(value, str):
        issues.append(f"{field} 必须是非空字符串")
        return ""
    problem = _valid_text(value, label=field, maximum=maximum)
    if problem is not None:
        issues.append(problem)
        return ""
    return value


def _optional_text(
    table: Mapping[str, object],
    field: str,
    *,
    issues: list[str],
    maximum: int,
) -> str:
    if field not in table:
        return ""
    value = table[field]
    if not isinstance(value, str):
        issues.append(f"{field} 必须是字符串")
        return ""
    if not value:
        return ""
    problem = _valid_text(value, label=field, maximum=maximum)
    if problem is not None:
        issues.append(problem)
        return ""
    return value


def _parse_project(
    project: str,
    table: Mapping[str, object],
) -> tuple[ProjectPolicy | None, tuple[PolicyIssue, ...]]:
    messages: list[str] = []

    def finish(
        policy: ProjectPolicy | None = None,
    ) -> tuple[ProjectPolicy | None, tuple[PolicyIssue, ...]]:
        return policy, tuple(_issue(project, message) for message in messages)

    project_problem = _valid_text(project, label="项目名", maximum=500)
    if project_problem is not None:
        return None, (_issue(project, project_problem),)

    for field in sorted(set(table) - _POLICY_FIELDS):
        messages.append(f"未知字段：{field}")

    mode = table.get("mode")
    if not isinstance(mode, str):
        messages.append("mode 必须是 local_only 或 cloud_allowed")
        return finish()
    if mode not in {"local_only", "cloud_allowed"}:
        messages.append(f"不支持的 mode：{mode}")
        return finish()

    notes = _optional_text(table, "notes", issues=messages, maximum=500)
    if mode == "local_only":
        for field in sorted(_CLOUD_ONLY_FIELDS & set(table)):
            messages.append(f"local_only 不允许字段：{field}")
        if messages:
            return finish()
        return (
            ProjectPolicy(
                project=project,
                mode="local_only",
                allowed_models=(),
                allowed_data=(),
                authorized_by="",
                authorized_at="",
                notes=notes,
            ),
            (),
        )

    if messages:
        return finish()

    allowed_models = _string_list(
        table,
        "allowed_models",
        issues=messages,
        maximum_items=100,
        maximum_length=200,
    )
    allowed_data_text = _string_list(
        table,
        "allowed_data",
        issues=messages,
        maximum_items=len(DATA_CLASSES),
        maximum_length=40,
    )
    allowed_data: list[DataClass] = []
    for item in allowed_data_text:
        if item not in DATA_CLASSES:
            messages.append(f"未知数据类别：{item}")
            continue
        allowed_data.append(item)

    authorized_by = _required_text(
        table,
        "authorized_by",
        issues=messages,
        maximum=100,
    )
    authorized_at = _required_text(
        table,
        "authorized_at",
        issues=messages,
        maximum=40,
    )
    if authorized_at:
        try:
            date.fromisoformat(authorized_at)
        except ValueError:
            messages.append("authorized_at 必须是 YYYY-MM-DD 日期")

    if messages:
        return finish()
    return (
        ProjectPolicy(
            project=project,
            mode="cloud_allowed",
            allowed_models=allowed_models,
            allowed_data=tuple(allowed_data),
            authorized_by=authorized_by,
            authorized_at=authorized_at,
            notes=notes,
        ),
        (),
    )


def parse_project(
    project: str,
    table: Mapping[str, object],
) -> tuple[ProjectPolicy | None, tuple[PolicyIssue, ...]]:
    """Validate one project table; shared by file loading and visual editing."""
    return _parse_project(project, table)


def parse_policies_bytes(
    path: Path,
    raw: bytes,
    *,
    exists: bool = True,
) -> PolicyDocument:
    """Validate policy bytes; callers decide whether the file existed."""
    fingerprint = (
        hashlib.sha256(raw).hexdigest()[:_FINGERPRINT_LENGTH] if exists else ""
    )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return PolicyDocument(
            path=path,
            exists=exists,
            fingerprint=fingerprint,
            policies={},
            issues=(_issue("", "策略文件必须是 UTF-8 文本"),),
        )
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        message = str(exc).replace("\n", " ")[:300]
        return PolicyDocument(
            path=path,
            exists=exists,
            fingerprint=fingerprint,
            policies={},
            issues=(_issue("", f"策略文件无法解析：{message}"),),
        )

    if not data:
        return PolicyDocument(
            path=path,
            exists=exists,
            fingerprint=fingerprint,
            policies={},
            issues=(),
        )

    unknown_top = sorted(set(data) - {"projects"})
    if unknown_top:
        messages = "、".join(unknown_top)
        return PolicyDocument(
            path=path,
            exists=exists,
            fingerprint=fingerprint,
            policies={},
            issues=(_issue("", f"未知顶层字段：{messages}"),),
        )
    projects = data.get("projects")
    if not isinstance(projects, dict):
        return PolicyDocument(
            path=path,
            exists=exists,
            fingerprint=fingerprint,
            policies={},
            issues=(_issue("", "缺少 projects 表"),),
        )

    policies: dict[str, ProjectPolicy] = {}
    issues: list[PolicyIssue] = []
    for raw_project, raw_policy in projects.items():
        project = raw_project if isinstance(raw_project, str) else str(raw_project)
        if not isinstance(raw_policy, dict):
            issues.append(_issue(project, "项目条目必须是表"))
            continue
        policy, project_issues = _parse_project(project, raw_policy)
        issues.extend(project_issues)
        if policy is not None:
            policies[project] = policy

    return PolicyDocument(
        path=path,
        exists=exists,
        fingerprint=fingerprint,
        policies=policies,
        issues=tuple(issues),
    )


def parse_policies_text(path: Path, text: str) -> PolicyDocument:
    return parse_policies_bytes(path, text.encode("utf-8"))


def load_policies(path: Path) -> PolicyDocument:
    """Read and validate the policy file; never raises for bad input."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return PolicyDocument(
            path=path,
            exists=False,
            fingerprint="",
            policies={},
            issues=(),
        )
    except OSError as exc:
        return PolicyDocument(
            path=path,
            exists=True,
            fingerprint="",
            policies={},
            issues=(_issue("", f"无法读取策略文件：{exc.strerror or type(exc).__name__}"),),
        )
    return parse_policies_bytes(path, raw)


class CloudEgressGate:
    """Mandatory authorization point before any cloud model request."""

    def __init__(self, policy_path: Path, audit_path: Path) -> None:
        self.policy_path = policy_path
        self.audit = AuditLog(audit_path)

    def summary(self) -> PolicyDocument:
        return load_policies(self.policy_path)

    def check(
        self,
        project: str,
        model: str,
        data_classes: Iterable[str],
    ) -> EgressDecision:
        classes = tuple(dict.fromkeys(data_classes))
        reasons: list[str] = []
        details: list[str] = []
        document = load_policies(self.policy_path)

        if not project:
            reasons.append("project_missing")
            details.append("未提供项目名。")
        if not model:
            reasons.append("model_missing")
            details.append("未提供模型标识。")
        if not classes:
            reasons.append("no_data_classes")
            details.append("未声明任何数据类别。")

        unknown_classes = [item for item in classes if item not in DATA_CLASSES]
        if unknown_classes:
            reasons.append("unknown_data_class")
            details.append("未知数据类别：" + "、".join(unknown_classes))

        mode = "none"
        policy: ProjectPolicy | None = None
        file_issues = document.file_issues()
        if file_issues:
            reasons.append("policy_file_invalid")
            details.extend(issue.message for issue in file_issues)
        elif project:
            project_issues = document.project_issues(project)
            if project_issues:
                reasons.append("policy_invalid")
                details.extend(issue.message for issue in project_issues)
            else:
                policy = document.policies.get(project)
                if policy is None:
                    reasons.append("project_not_configured")
                    details.append("未找到项目策略；默认拒绝云模型出机。")
                else:
                    mode = policy.mode
                    if policy.mode == "local_only":
                        reasons.append("local_only")
                        details.append(f"项目 {project!r} 为仅本地模式，禁止云模型出机。")
                    else:
                        if model and model not in policy.allowed_models:
                            reasons.append("model_not_allowed")
                            details.append(f"模型 {model!r} 不在项目允许列表。")
                        disallowed = [
                            item
                            for item in classes
                            if item in DATA_CLASSES and item not in policy.allowed_data
                        ]
                        if disallowed:
                            reasons.append("data_class_not_allowed")
                            details.append("数据类别不在允许列表：" + "、".join(disallowed))

        allowed = not reasons
        decision = EgressDecision(
            allowed=allowed,
            project=project,
            model=model,
            data_classes=classes,
            mode=mode,
            reasons=tuple(reasons),
            detail="" if allowed else "；".join(details),
            policy_fingerprint=document.fingerprint,
        )
        action = "egress.allowed" if allowed else "egress.blocked"
        try:
            self.audit.append(
                action,
                project=project,
                model=model,
                mode=mode,
                data_classes=list(classes),
                reasons=list(reasons),
                policy_fingerprint=document.fingerprint,
                detail=decision.detail,
            )
        except (OSError, TypeError, ValueError) as exc:
            message = f"审计日志写入失败，已按拒绝处理：{str(exc)[:200]}"
            return replace(
                decision,
                allowed=False,
                reasons=(*decision.reasons, "audit_write_failed"),
                detail=(decision.detail + "；" if decision.detail else "") + message,
            )
        return decision
