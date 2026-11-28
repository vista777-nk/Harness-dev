"""Pydantic models shared by the store, the event log, and the HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RunStatus = Literal["created", "running", "succeeded", "failed", "cancelled", "unknown"]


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
