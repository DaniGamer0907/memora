"""Acceso SQL a `memory_events` (auditoría)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from memora.domain.ids import new_id, utcnow_iso
from memora.domain.models import MemoryEvent


def _row_to_event(row: sqlite3.Row) -> MemoryEvent:
    return MemoryEvent(
        id=row["id"],
        profile_id=row["profile_id"],
        event_type=row["event_type"],
        memory_ids=json.loads(row["memory_ids_json"]) if row["memory_ids_json"] else [],
        details=json.loads(row["details_json"]) if row["details_json"] else {},
        created_at=row["created_at"],
    )


def log_event(
    conn: sqlite3.Connection,
    *,
    event_type: str,
    profile_id: str | None = None,
    memory_ids: tuple[str, ...] | list[str] = (),
    details: dict[str, Any] | None = None,
) -> MemoryEvent:
    """Registra un evento de auditoría.

    `details` NUNCA debe llevar el texto completo del usuario, secretos (claves,
    tokens) ni contenido sensible: solo metadatos (ids, categorías, decisiones,
    motivos, contadores). El contenido de un recuerdo se consulta por su ID.
    """
    event_id = new_id("evt")
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO memory_events (id, profile_id, event_type, memory_ids_json, details_json, "
        "created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (
            event_id,
            profile_id,
            event_type,
            json.dumps(list(memory_ids)),
            json.dumps(details or {}, ensure_ascii=False),
            now,
        ),
    )
    return MemoryEvent(
        id=event_id,
        profile_id=profile_id,
        event_type=event_type,
        memory_ids=list(memory_ids),
        details=details or {},
        created_at=now,
    )


def list_events(
    conn: sqlite3.Connection,
    *,
    profile_id: str | None = None,
    event_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[MemoryEvent], int]:
    """Eventos más recientes primero. Devuelve (página, total con los filtros)."""
    clauses: list[str] = []
    params: list[Any] = []
    if profile_id is not None:
        clauses.append("profile_id = ?")
        params.append(profile_id)
    if event_type is not None:
        clauses.append("event_type = ?")
        params.append(event_type)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = conn.execute(f"SELECT COUNT(*) FROM memory_events {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM memory_events {where} ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return [_row_to_event(row) for row in rows], total
