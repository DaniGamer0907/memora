"""Acceso SQL a `memory_versions` (historial de valores de un recuerdo)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from memora.domain.ids import new_id, utcnow_iso
from memora.domain.models import MemoryVersion


def _dump(value: Any) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False)


def _load(raw: str | None) -> Any:
    return None if raw is None else json.loads(raw)


def _row_to_version(row: sqlite3.Row) -> MemoryVersion:
    return MemoryVersion(
        id=row["id"],
        memory_id=row["memory_id"],
        previous_value=_load(row["previous_value_json"]),
        new_value=_load(row["new_value_json"]),
        change_reason=row["change_reason"],
        source=row["source"],
        created_at=row["created_at"],
    )


def add_version(
    conn: sqlite3.Connection,
    *,
    memory_id: str,
    previous_value: Any,
    new_value: Any,
    change_reason: str | None,
    source: str | None,
    source_memory_id: str | None = None,
) -> MemoryVersion:
    """Añade una versión. `source_memory_id`: si `previous_value` es copia del valor de otro
    recuerdo, cuyo borrado debe llevarse esta copia (CASCADE)."""
    version_id = new_id("ver")
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO memory_versions (id, memory_id, previous_value_json, new_value_json, "
        "change_reason, source, created_at, source_memory_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            version_id,
            memory_id,
            _dump(previous_value),
            _dump(new_value),
            change_reason,
            source,
            now,
            source_memory_id,
        ),
    )
    return MemoryVersion(
        id=version_id,
        memory_id=memory_id,
        previous_value=previous_value,
        new_value=new_value,
        change_reason=change_reason,
        source=source,
        created_at=now,
    )


def list_versions(conn: sqlite3.Connection, memory_id: str) -> list[MemoryVersion]:
    """Versiones de la más antigua a la más reciente."""
    rows = conn.execute(
        "SELECT * FROM memory_versions WHERE memory_id = ? ORDER BY created_at, rowid",
        (memory_id,),
    ).fetchall()
    return [_row_to_version(row) for row in rows]
