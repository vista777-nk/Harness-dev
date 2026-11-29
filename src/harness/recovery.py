"""Durable checkpoints and startup interruption semantics.

The event log is the source of truth for checkpoints. SQLite only indexes the
current run state. A backend restart cannot prove that an external process is
gone, so it marks previously running runs as interrupted and leaves the next
decision to an explicit, audited resume.
"""

from __future__ import annotations

import re

from pydantic import ValidationError

from .config import utc_now
from .events import EventLog
from .models import Checkpoint, Event, EventIn
from .store import RunStore

_CHECKPOINT_ID_RE = re.compile(r"^[a-f0-9]{32}$")


class RecoveryError(RuntimeError):
    """Raised when a checkpoint event cannot be reconstructed safely."""


def checkpoint_from_event(event: Event) -> Checkpoint:
    """Strictly reconstruct a checkpoint from one event.

    Unknown or malformed checkpoint payloads are errors, never skipped: the
    event log must remain trustworthy for recovery decisions.
    """
    if event.type != "run.checkpoint":
        raise RecoveryError(f"event #{event.seq} is not a checkpoint")
    payload = event.payload
    checkpoint_id = payload.get("checkpoint_id")
    if not isinstance(checkpoint_id, str) or not _CHECKPOINT_ID_RE.fullmatch(
        checkpoint_id
    ):
        raise RecoveryError(
            f"event #{event.seq} has an invalid checkpoint_id"
        )
    try:
        return Checkpoint(
            id=checkpoint_id,
            run_id=event.run_id,
            seq=event.seq,
            created_at=event.ts,
            label=payload["label"],
            note=payload.get("note", ""),
            external_state=payload["external_state"],
        )
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise RecoveryError(
            f"event #{event.seq} is not a valid checkpoint: {exc}"
        ) from exc


def read_checkpoints(event_log: EventLog, run_id: str) -> list[Checkpoint]:
    """Return all valid checkpoints in event order."""
    return [
        checkpoint_from_event(event)
        for event in event_log.read(run_id)
        if event.type == "run.checkpoint"
    ]


def recover_interrupted_runs(
    store: RunStore,
    event_log: EventLog,
) -> list[str]:
    """Flag runs left ``running`` by a previous backend process.

    The event is appended before the index is updated so the change is
    traceable even if the process dies between the two writes. No command is
    replayed and no external process is inspected.
    """
    detected_at = utc_now()
    recovered: list[str] = []
    for run in store.list_runs_by_status("running"):
        event_log.append(
            run.id,
            EventIn(
                type="run.interrupted",
                payload={
                    "reason": "backend_restart",
                    "previous_status": "running",
                    "detected_at": detected_at,
                },
            ),
        )
        if store.update_status(run.id, "interrupted") is None:
            raise RecoveryError(f"run disappeared during recovery: {run.id}")
        recovered.append(run.id)
    return recovered
