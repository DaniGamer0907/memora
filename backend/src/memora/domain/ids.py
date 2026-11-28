"""IDs y timestamps: siempre generados en backend, nunca por el LLM ni el cliente."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone


def new_id(prefix: str) -> str:
    """ID opaco con prefijo legible, p. ej. `mem_3f2a...`."""
    return f"{prefix}_{uuid.uuid4().hex}"


def utcnow_iso() -> str:
    """Instante actual en ISO-8601 UTC, p. ej. `2026-11-28T15:04:05.123Z`."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
