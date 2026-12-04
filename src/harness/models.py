"""Pydantic models shared by the store, the event log, and the HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .policy import DataClass, PolicyMode

ActionTool = Literal["run_command", "list_files", "read_file"]
ReadOnlyTool = Literal["list_files", "read_file"]
ActionStatus = Literal[
    "pending_approval",
    "approved",
    "running",
    "succeeded",
    "failed",
    "timed_out",
    "cancelled",
    "rejected",
    "interrupted",
]
ApprovalSource = Literal["manual", "grant"]
GrantStatus = Literal["active", "ended", "revoked", "expired", "interrupted"]
UsageOutcome = Literal["ok", "failed", "unresolved"]

RunStatus = Literal[
    "created",
    "running",
    "interrupted",
    "succeeded",
    "failed",
    "cancelled",
    "unknown",
]
ExternalState = Literal["not_running", "completed", "running", "unknown"]
VerifiedExternalState = Literal["not_running", "completed", "running"]


def _default_grant_tools() -> list[ReadOnlyTool]:
    return ["list_files", "read_file"]


def _default_data_classes() -> list[DataClass]:
    return ["prompt"]


class RunCreate(BaseModel):
    """Fields accepted when a new run is registered."""

    title: str = Field(min_length=1, max_length=200)
    project: str | None = Field(default=None, max_length=500)
    model: str | None = Field(default=None, max_length=200)
    workspace_id: str = Field(default="", pattern=r"^(?:[a-f0-9]{32})?$")
    metadata: dict[str, Any] = Field(default_factory=dict)


class Run(RunCreate):
    """A tracked unit of work with a stable identity."""

    id: str
    status: RunStatus = "created"
    created_at: str
    updated_at: str


class RunStatusUpdate(BaseModel):
    status: RunStatus


class CheckpointCreate(BaseModel):
    """A durable statement about where a run can be picked up.

    ``external_state`` is an assertion made by the caller at checkpoint time;
    Harness does not inspect external processes or files.
    """

    label: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=4000)
    external_state: ExternalState = "unknown"

    @field_validator("label", "note")
    @classmethod
    def _clean_checkpoint_text(cls, value: str, info: ValidationInfo) -> str:
        value = value.strip()
        if info.field_name == "label" and not value:
            raise ValueError("checkpoint label must not be blank")
        if "\x00" in value:
            raise ValueError("checkpoint text must not contain NUL")
        return value


class Checkpoint(BaseModel):
    """A checkpoint reconstructed from the run event log."""

    id: str
    run_id: str
    seq: int
    created_at: str
    label: str
    note: str
    external_state: ExternalState


class ResumeRequest(BaseModel):
    """Explicitly resume from the latest checkpoint after verifying external state."""

    checkpoint_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    external_state: VerifiedExternalState
    note: str = Field(min_length=1, max_length=4000)

    @field_validator("note")
    @classmethod
    def _clean_resume_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("resume note must not be blank")
        if "\x00" in value:
            raise ValueError("resume note must not contain NUL")
        return value


class ProjectCreate(BaseModel):
    """Register one local project root and explicitly enabled tools."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    root: str = Field(min_length=1, max_length=1000)
    allowed_tools: list[ActionTool] = Field(default_factory=list, max_length=8)

    @field_validator("name", "root")
    @classmethod
    def _clean_project_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("project fields must not be blank")
        if "\x00" in value:
            raise ValueError("project fields must not contain NUL")
        return value


class Project(BaseModel):
    """A registered project root; paths are canonical absolute paths."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    name: str
    root: str
    allowed_tools: list[ActionTool]
    created_at: str
    updated_at: str


WorkspaceKind = Literal["windows_local", "wsl2", "ssh_remote"]


class SshTarget(BaseModel):
    """Explicit SSH endpoint; keys stay in ssh-agent, never in this model."""

    model_config = ConfigDict(extra="forbid")

    host: str = Field(
        min_length=1,
        max_length=255,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:%-]*$",
    )
    port: int = Field(default=22, ge=1, le=65535)
    user: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]*$",
    )
    known_hosts: str = Field(min_length=1, max_length=1000)

    @field_validator("known_hosts")
    @classmethod
    def _clean_known_hosts(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("known_hosts must not be blank")
        if "\x00" in value or any(ord(char) < 32 for char in value):
            raise ValueError("known_hosts must not contain control characters")
        return value


class WorkspaceCreate(BaseModel):
    """Register one execution target inside an existing project."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    name: str = Field(min_length=1, max_length=100)
    kind: WorkspaceKind
    root: str = Field(min_length=1, max_length=1000)
    distro: str = Field(default="", max_length=100)
    ssh: SshTarget | None = None

    @field_validator("name", "root", "distro")
    @classmethod
    def _clean_workspace_text(cls, value: str) -> str:
        value = value.strip()
        if "\x00" in value or any(ord(char) < 32 for char in value):
            raise ValueError("workspace fields must not contain control characters")
        return value

    @field_validator("name")
    @classmethod
    def _require_name(cls, value: str) -> str:
        if not value:
            raise ValueError("workspace name must not be blank")
        return value


class Workspace(BaseModel):
    """A registered execution target; paths use the target's native syntax."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    project_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    name: str
    kind: WorkspaceKind
    root: str
    distro: str = ""
    ssh: SshTarget | None = None
    created_at: str
    updated_at: str


class WorkspaceCapabilities(BaseModel):
    """Explicit capability matrix; false means unsupported, not untested."""

    probe: bool = False
    run: bool = False
    read: bool = False
    write: bool = False
    git: bool = False
    process: bool = False
    desktop: bool = False


class WorkspaceProbe(BaseModel):
    """A bounded, read-only probe result. Failures are data, not exceptions."""

    workspace_id: str
    project_id: str
    kind: WorkspaceKind
    reachable: bool
    root_exists: bool
    checked_at: str
    os: str = ""
    arch: str = ""
    distro: str = ""
    shell: str = ""
    python: str = ""
    git: str = ""
    error_type: str = ""
    error_detail: str = ""
    capabilities: WorkspaceCapabilities = Field(default_factory=WorkspaceCapabilities)


class WorkspaceFileRequest(BaseModel):
    """One explicitly authorized remote list/read operation."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(default=".", min_length=1, max_length=4000)
    authorize: bool = False

    @field_validator("path")
    @classmethod
    def _clean_path(cls, value: str) -> str:
        if "\x00" in value or any(ord(char) < 32 for char in value):
            raise ValueError("path must not contain control characters")
        if not value.strip():
            raise ValueError("path must not be blank")
        return value


class WorkspaceFileEntry(BaseModel):
    name: str
    path: str
    kind: Literal["file", "directory", "symlink", "other"]
    size: int | None = None


class WorkspaceDirectoryListing(BaseModel):
    workspace_id: str
    path: str
    entries: list[WorkspaceFileEntry]
    truncated: bool = False
    checked_at: str


class WorkspaceFileContent(BaseModel):
    workspace_id: str
    path: str
    size: int
    sha256: str
    content: str
    checked_at: str


class DirectoryPickResult(BaseModel):
    """A directory chosen in the OS dialog; empty when cancelled."""

    path: str = ""
    cancelled: bool = False


class ToolInfo(BaseModel):
    """A tool visible to the local UI and, later, the Agent loop."""

    name: ActionTool
    description: str
    approval_required: bool = True
    command_scoped: bool = False


class ActionCreate(BaseModel):
    """A proposed local action. Creation never starts a process."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    tool: ActionTool = "run_command"
    argv: list[str] = Field(default_factory=list, max_length=64)
    path: str = Field(default="", max_length=4000)
    cwd: str = Field(default=".", min_length=1, max_length=1000)
    timeout_seconds: int = Field(default=300, ge=1, le=3600)
    expected_exit_code: int = Field(default=0, ge=-255, le=255)
    purpose: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _validate_tool_arguments(self) -> ActionCreate:
        if self.tool == "run_command":
            if not self.argv:
                raise ValueError("run_command must include argv")
            if self.path:
                raise ValueError("run_command must not include path")
            return self
        if self.argv:
            raise ValueError(f"{self.tool} must not include argv")
        cleaned = self.path.strip()
        if not cleaned:
            raise ValueError(f"{self.tool} must include path")
        if cleaned != self.path:
            raise ValueError("path must not have leading or trailing whitespace")
        if any(ord(char) < 32 or ord(char) == 127 for char in self.path):
            raise ValueError("path must not contain control characters")
        return self

    @field_validator("argv")
    @classmethod
    def _clean_argv(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for index, item in enumerate(value, start=1):
            item = item.strip()
            if not item:
                raise ValueError(f"argv item {index} must not be blank")
            if len(item) > 1000:
                raise ValueError(f"argv item {index} is too long")
            if "\x00" in item:
                raise ValueError(f"argv item {index} must not contain NUL")
            cleaned.append(item)
        if not cleaned:
            raise ValueError("argv must contain an executable")
        return cleaned

    @field_validator("cwd", "purpose")
    @classmethod
    def _clean_action_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("action text must not be blank")
        if "\x00" in value:
            raise ValueError("action text must not contain NUL")
        return value


class ActionApproval(BaseModel):
    """An explicit per-action approval or rejection note."""

    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=1, max_length=2000)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("approval note must not be blank")
        if "\x00" in value:
            raise ValueError("approval note must not contain NUL")
        return value


class ActionCancel(BaseModel):
    """A request to stop an approved or running action."""

    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=1, max_length=2000)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("cancel note must not be blank")
        if "\x00" in value:
            raise ValueError("cancel note must not contain NUL")
        return value


class EventIn(BaseModel):
    """An event supplied by a caller."""

    type: str = Field(min_length=1, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)


class Event(BaseModel):
    """An event as stored and returned by the API."""

    seq: int
    run_id: str
    ts: str
    type: str
    payload: dict[str, Any]


class ArtifactIn(BaseModel):
    """An artifact uploaded as base64 to keep the first API dependency-free."""

    name: str = Field(min_length=1, max_length=255)
    media_type: str = Field(default="application/octet-stream", max_length=200)
    content_base64: str


class Artifact(BaseModel):
    """Metadata for content-addressed bytes on disk."""

    sha256: str
    size: int
    media_type: str
    name: str


class Action(BaseModel):
    """Persisted action metadata; output bytes live in artifacts, not here."""

    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    project_id: str
    project_name: str
    workspace_id: str = ""
    workspace_name: str = ""
    target_kind: str = ""
    target_root: str = ""
    target_distro: str = ""
    pid_scope: str = "process"
    stop_result: str = ""
    tool: ActionTool
    argv: list[str] = Field(default_factory=list)
    path: str = ""
    resolved_path: str = ""
    resolved_executable: str = ""
    cwd: str = "."
    timeout_seconds: int
    expected_exit_code: int
    purpose: str
    status: ActionStatus
    created_at: str
    updated_at: str
    approved_at: str | None = None
    approval_note: str = ""
    approval_source: ApprovalSource = "manual"
    grant_id: str = Field(default="", max_length=32)
    cancel_note: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    pid: int | None = None
    exit_code: int | None = None
    duration_ms: int | None = None
    timed_out: bool = False
    cancel_requested: bool = False
    stdout_artifact: Artifact | None = None
    stderr_artifact: Artifact | None = None
    stdout_bytes: int = 0
    stderr_bytes: int = 0
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    file_artifact: Artifact | None = None
    file_size: int = 0
    file_sha256: str = ""
    file_entries: list[WorkspaceFileEntry] = Field(default_factory=list)
    file_truncated: bool = False
    error_type: str = ""
    error_detail: str = ""
    policy_mode: str = ""
    policy_fingerprint: str = ""


class ActionView(Action):
    """Action metadata plus bounded text previews read from artifacts."""

    stdout_preview: str = ""
    stderr_preview: str = ""
    file_preview: str = ""


class CredentialSave(BaseModel):
    """A key supplied by the local UI; it is never echoed back."""

    key: str = Field(min_length=8, max_length=4096)
    display_name: str | None = Field(default=None, max_length=100)

    @field_validator("key")
    @classmethod
    def _reject_control_characters(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 8:
            raise ValueError("key must be at least 8 characters")
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("key must not contain control characters")
        return value


class Credential(BaseModel):
    """Credential metadata safe to return; contains no secret material."""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    profile: str
    display_name: str
    masked: str
    fingerprint: str
    updated_at: str


class PolicyProjectView(BaseModel):
    """A valid project policy as shown by the local API."""

    project: str
    mode: PolicyMode
    allowed_models: list[str]
    allowed_data: list[DataClass]
    authorized_by: str
    authorized_at: str
    notes: str


class PolicyIssueView(BaseModel):
    project: str
    message: str


class PolicySummary(BaseModel):
    """Effective policy file status; it never grants permission by itself."""

    path: str
    exists: bool
    default_decision: Literal["deny"] = "deny"
    fingerprint: str
    projects: list[PolicyProjectView]
    issues: list[PolicyIssueView]


class PolicyDraft(BaseModel):
    """A project policy form; validation is repeated by the policy parser."""

    project: str = Field(min_length=1, max_length=500)
    mode: PolicyMode
    allowed_models: list[str] = Field(default_factory=list, max_length=100)
    allowed_data: list[DataClass] = Field(default_factory=list, max_length=8)
    authorized_by: str = Field(default="", max_length=100)
    authorized_at: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=500)


class PolicyUpdateRequest(PolicyDraft):
    expected_fingerprint: str = Field(default="", max_length=64)


class PolicyPreviewResult(BaseModel):
    valid: bool
    toml: str
    diff: str
    issues: list[str]
    fingerprint: str


class PolicySaveResult(BaseModel):
    summary: PolicySummary
    backup: str | None
    diff: str


class EgressCheck(BaseModel):
    """A cloud egress preflight; contains labels only, never payload content."""

    project: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    data_classes: list[DataClass] = Field(min_length=1, max_length=8)


class EgressDecisionView(BaseModel):
    """The gate decision and its reasons, safe to return and audit."""

    model_config = ConfigDict(from_attributes=True)

    allowed: bool
    project: str
    model: str
    data_classes: list[str]
    mode: str
    reasons: list[str]
    detail: str
    policy_fingerprint: str


class ModelProbeRequest(BaseModel):
    """Identify a stored credential; probing sends no project data."""

    provider: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    profile: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")


class ModelProbeResult(BaseModel):
    """Models reported by an OpenAI-compatible provider."""

    provider: str
    base_url: str
    models: list[str]
    latency_ms: int


class ModelChatRequest(BaseModel):
    """One explicit chat call; the prompt is always checked as ``prompt``."""

    provider: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    profile: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    model: str = Field(min_length=1, max_length=200)
    prompt: str = Field(min_length=1, max_length=20_000)
    data_classes: list[DataClass] = Field(
        default_factory=_default_data_classes,
        min_length=1,
        max_length=8,
    )
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=8192)

    @field_validator("prompt")
    @classmethod
    def _clean_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("prompt must not be blank")
        if "\x00" in value:
            raise ValueError("prompt must not contain NUL")
        return value


class ModelUsage(BaseModel):
    """Token usage as reported by the provider; fields may be absent."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class ModelChatResult(BaseModel):
    """A completed call; content is returned but not persisted by Harness."""

    run_id: str
    provider: str
    profile: str
    model: str
    response_model: str
    request_id: str
    content: str
    finish_reason: str
    usage: ModelUsage
    latency_ms: int
    data_classes: list[DataClass]
    policy_fingerprint: str


AgentStatus = Literal[
    "requesting",
    "waiting_action",
    "completed",
    "failed",
    "limit_reached",
    "cancelled",
    "interrupted",
]
AGENT_ACTIVE_STATUSES: frozenset[AgentStatus] = frozenset(
    {"requesting", "waiting_action"}
)
AGENT_TERMINAL_STATUSES: frozenset[AgentStatus] = frozenset(
    {"completed", "failed", "limit_reached", "cancelled", "interrupted"}
)


class AgentToolCall(BaseModel):
    """One provider-native tool call kept in the local loop transcript."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    arguments: str = Field(max_length=8000)


class AgentMessage(BaseModel):
    """One transcript message. Contents stay in SQLite, never in events."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    tool_calls: list[AgentToolCall] = Field(default_factory=list)
    tool_call_id: str | None = Field(default=None, max_length=100)


class AutonomyGrantRequest(BaseModel):
    """A one-run read-only grant requested when starting a loop."""

    model_config = ConfigDict(extra="forbid")

    tools: list[ReadOnlyTool] = Field(
        default_factory=_default_grant_tools,
        min_length=1,
        max_length=2,
    )
    max_wall_clock_seconds: int = Field(default=900, ge=1, le=900)

    @field_validator("tools")
    @classmethod
    def _unique_tools(cls, value: list[ReadOnlyTool]) -> list[ReadOnlyTool]:
        if len(value) != len(set(value)):
            raise ValueError("grant tools must not contain duplicates")
        return value


class AutonomyGrant(BaseModel):
    """Persisted scope of one explicit read-only autonomy grant."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    status: GrantStatus = "active"
    project_id: str
    project_name: str
    workspace_id: str
    provider: str
    profile: str
    model: str
    tools: list[ReadOnlyTool]
    data_classes: list[DataClass]
    max_steps: int
    max_wall_clock_seconds: int
    started_at: str
    expires_at: str
    ended_at: str = ""
    end_reason: str = ""


class AgentLoopCreate(BaseModel):
    """Start one model loop scoped to a registered project."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    profile: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    model: str = Field(min_length=1, max_length=200)
    prompt: str = Field(min_length=1, max_length=20_000)
    data_classes: list[DataClass] = Field(
        default_factory=_default_data_classes,
        max_length=8,
    )
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=8192)
    max_steps: int = Field(default=6, ge=1, le=12)
    max_total_tokens: int = Field(default=20_000, ge=1, le=200_000)
    grant: AutonomyGrantRequest | None = None

    @field_validator("prompt")
    @classmethod
    def _clean_agent_prompt(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("prompt must not be blank")
        if "\x00" in value:
            raise ValueError("prompt must not contain NUL")
        return value


class AgentCancel(BaseModel):
    """Stop one waiting loop without touching its proposed action."""

    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=1, max_length=2000)

    @field_validator("note")
    @classmethod
    def _clean_agent_cancel_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("cancel note must not be blank")
        if "\x00" in value:
            raise ValueError("cancel note must not contain NUL")
        return value


class AgentGrantRevoke(BaseModel):
    """Revoke a one-run grant; the note is optional in D1."""

    model_config = ConfigDict(extra="forbid")

    note: str = Field(default="", max_length=2000)

    @field_validator("note")
    @classmethod
    def _clean_revoke_note(cls, value: str) -> str:
        value = value.strip()
        if "\x00" in value:
            raise ValueError("revoke note must not contain NUL")
        return value


class AgentLoop(BaseModel):
    """Persisted loop state and transcript; the event log holds metadata only."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    project_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    project_name: str
    provider: str
    profile: str
    model: str
    prompt: str
    data_classes: list[DataClass]
    allowed_tools: list[ActionTool]
    temperature: float | None
    max_tokens: int
    max_steps: int
    max_total_tokens: int
    grant: AutonomyGrant | None = None
    status: AgentStatus
    steps: int = 0
    tokens_used: int = 0
    usage_unknown: bool = False
    messages: list[AgentMessage] = Field(default_factory=list)
    action_ids: list[str] = Field(default_factory=list)
    last_action_id: str | None = None
    last_tool_call_id: str | None = None
    last_assistant_text: str = ""
    error_type: str = ""
    error_detail: str = ""
    created_at: str
    updated_at: str


class AgentLoopView(AgentLoop):
    """Loop state plus the most recent action, if it still exists."""

    last_action: ActionView | None = None
    wall_clock_remaining_seconds: int = 0


DelegationStatus = Literal[
    "starting",
    "running",
    "completed",
    "failed",
    "cancelled",
    "interrupted",
]
DELEGATION_ACTIVE_STATUSES: frozenset[DelegationStatus] = frozenset(
    {"starting", "running"}
)
DelegationOutcome = Literal[
    "completed",
    "failed",
    "cancelled",
    "interrupted",
    "limit_reached",
]


class DelegationCreate(BaseModel):
    """User-initiated single-subagent delegation for one parent run."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    phase: str | None = Field(default=None, max_length=100)
    provider: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    profile: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    model: str = Field(min_length=1, max_length=200)
    prompt: str = Field(min_length=1, max_length=20_000)
    data_classes: list[DataClass] = Field(
        default_factory=_default_data_classes,
        max_length=8,
    )
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=8192)
    max_steps: int = Field(default=6, ge=1, le=12)
    max_total_tokens: int = Field(default=20_000, ge=1, le=200_000)
    grant: AutonomyGrantRequest | None = None

    @field_validator("name", "prompt", "phase")
    @classmethod
    def _clean_delegation_text(
        cls,
        value: str | None,
        info: ValidationInfo,
    ) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value and info.field_name in {"name", "prompt"}:
            raise ValueError(f"{info.field_name} must not be blank")
        if "\x00" in value:
            raise ValueError(f"{info.field_name} must not contain NUL")
        return value

    def to_loop(self) -> AgentLoopCreate:
        return AgentLoopCreate(
            provider=self.provider,
            profile=self.profile,
            model=self.model,
            prompt=self.prompt,
            data_classes=self.data_classes,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            max_steps=self.max_steps,
            max_total_tokens=self.max_total_tokens,
            grant=self.grant,
        )


class DelegationBudget(BaseModel):
    """Reserved tree budget; D2 records it but D3 enforces it."""

    model_config = ConfigDict(extra="forbid")

    max_steps: int = 12
    max_wall_clock_seconds: int = 900


class DelegationMember(BaseModel):
    """One subagent slot in a delegation; D2 always has exactly one."""

    model_config = ConfigDict(extra="forbid")

    seq: int = 1
    label: str
    phase: str | None = None
    child_run_id: str
    loop_id: str = ""
    grant_id: str = ""
    status: DelegationStatus = "starting"
    outcome: str = ""
    started_at: str
    ended_at: str = ""
    duration_ms: int = 0
    steps: int = 0
    tokens: int = 0
    usage_unknown: bool = False
    failure_position: str = ""
    task_id: str = ""
    owner: str = ""
    depends_on: list[str] = Field(default_factory=list)
    ready: bool | None = None


class Delegation(BaseModel):
    """Persisted delegation ledger entry."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    parent_run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    child_run_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    name: str
    project: str
    workspace_id: str = ""
    provider: str
    profile: str
    model: str
    status: DelegationStatus
    phase: str | None = None
    budget: DelegationBudget = Field(default_factory=DelegationBudget)
    members: list[DelegationMember] = Field(default_factory=list)
    stop_reason: str = ""
    error_type: str = ""
    error_detail: str = ""
    created_at: str
    updated_at: str
    ended_at: str = ""
    task_id: str = ""
    owner: str = ""
    depends_on: list[str] = Field(default_factory=list)
    ready: bool | None = None


class DelegationView(Delegation):
    """Delegation plus the child run and its latest loop for resume."""

    child_run: Run | None = None
    child_loop: AgentLoopView | None = None


MemoryDocKind = Literal["run", "event", "artifact"]


class MemoryHit(BaseModel):
    """One local search hit; built from metadata only, never artifact bytes."""

    doc_id: str
    kind: MemoryDocKind
    run_id: str
    project: str
    title: str
    snippet: str
    status: str
    model: str
    created_at: str
    updated_at: str
    workspace_id: str = ""
    task_id: str = ""
    owner: str = ""
    depends_on: list[str] = Field(default_factory=list)
    ready: bool | None = None
    rank: float | None = None


class MemorySearchResult(BaseModel):
    query: str
    total: int
    hits: list[MemoryHit]
    indexed_at: str


class MemoryStatus(BaseModel):
    """Derived index state; the event log and run store stay authoritative."""

    available: bool
    detail: str
    tokenizer: str
    docs: int
    runs_indexed: int
    events_indexed: int
    artifacts_indexed: int
    last_sync_at: str
    sync_error: str
    runs_truncated: bool
    workspace_id: str = ""


class MemoryTimelineEntry(BaseModel):
    run_id: str
    title: str
    project: str
    status: str
    model: str
    event_count: int
    created_at: str
    updated_at: str
    workspace_id: str = ""
    task_id: str = ""
    owner: str = ""
    depends_on: list[str] = Field(default_factory=list)
    ready: bool | None = None


class MemoryTimeline(BaseModel):
    project: str
    entries: list[MemoryTimelineEntry]
    indexed_at: str


class ResumeSummaryCheckpoint(BaseModel):
    id: str
    seq: int
    label: str
    external_state: str
    created_at: str


class ResumeSummaryEvent(BaseModel):
    seq: int
    ts: str
    type: str
    summary: str


class ResumeSummaryArtifact(BaseModel):
    sha256: str
    name: str
    media_type: str
    size: int
    seq: int


class ResumeSummaryAction(BaseModel):
    action_id: str
    tool: str
    status: str
    purpose: str
    exit_code: int | None = None


class ResumeSummaryModelCall(BaseModel):
    provider: str
    model: str
    status: Literal["requested", "responded", "failed"]
    ts: str


class ResumeSummary(BaseModel):
    """A deterministic handoff summary; no model is called to build it."""

    run_id: str
    title: str
    project: str
    model: str
    status: RunStatus
    created_at: str
    updated_at: str
    event_count: int
    checkpoints: list[ResumeSummaryCheckpoint]
    latest_events: list[ResumeSummaryEvent]
    artifacts: list[ResumeSummaryArtifact]
    actions: list[ResumeSummaryAction]
    recent_model_calls: list[ResumeSummaryModelCall]
    next_steps: list[str]
    generated_at: str
    source: Literal["deterministic_rules"] = "deterministic_rules"
    model_calls_made: Literal[0] = 0
    workspace_id: str = ""


class UsageEntry(BaseModel):
    """One model call projected from the event log; never estimates usage."""

    run_id: str
    run_title: str
    project: str
    loop_id: str = ""
    step: int = 0
    provider: str
    model: str
    tool: str = ""
    data_classes: list[str]
    primary_data_class: str = ""
    outcome: UsageOutcome
    error_type: str = ""
    stage: str = ""
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    usage_unknown: bool = False
    latency_ms: int = 0
    requested_at: str


class UsageBucket(BaseModel):
    key: str
    label: str = ""
    calls: int = 0
    known_usage_calls: int = 0
    unknown_usage_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    failures: int = 0
    unresolved: int = 0
    latency_ms: int = 0


class UsageLedger(BaseModel):
    """Derived token and latency ledger; incomplete totals stay explicit."""

    generated_at: str
    incomplete: bool
    scanned_runs: int
    run_limit: int
    truncated: bool
    calls: int
    known_usage_calls: int
    unknown_usage_calls: int
    failures: int
    unresolved: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: int
    issues: list[str]
    entries: list[UsageEntry]
    by_project: list[UsageBucket]
    by_run: list[UsageBucket]
    by_model: list[UsageBucket]
    by_tool: list[UsageBucket]
    by_data_class: list[UsageBucket]
