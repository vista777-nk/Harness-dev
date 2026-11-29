"""Pydantic models shared by the store, the event log, and the HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from .policy import DataClass, PolicyMode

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


def _default_data_classes() -> list[DataClass]:
    return ["prompt"]


class RunCreate(BaseModel):
    """Fields accepted when a new run is registered."""

    title: str = Field(min_length=1, max_length=200)
    project: str | None = Field(default=None, max_length=500)
    model: str | None = Field(default=None, max_length=200)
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
