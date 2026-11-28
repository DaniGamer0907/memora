"""Acceso SQL a `memories`. Solo SQL: la política y el ciclo de vida viven en servicios."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from memora.domain.enums import ConsentStatus, MemoryKind, MemoryScope, MemoryStatus, Sensitivity
from memora.domain.ids import new_id, utcnow_iso
from memora.domain.models import Memory

_COLUMNS = (
    "id, profile_id, scope, kind, category, canonical_key, subject, predicate, value_json, "
    "content, importance, confidence, sensitivity, consent_status, source, status, created_at, "
    "updated_at, last_accessed_at, expires_at, access_count"
)

# Campos que update_memory_fields acepta (`value` se guarda en value_json).
_UPDATABLE = {
    "value",
    "content",
    "importance",
    "confidence",
    "expires_at",
    "status",
    "consent_status",
}


def _row_to_memory(row: sqlite3.Row) -> Memory:
    data = dict(row)
    raw = data.pop("value_json")
    data["value"] = None if raw is None else json.loads(raw)
    return Memory.model_validate(data)


def _enum_value(value: Any) -> Any:
    return value.value if hasattr(value, "value") else value


def insert_memory(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    scope: MemoryScope | str,
    kind: MemoryKind | str,
    category: str,
    canonical_key: str | None,
    subject: str | None,
    predicate: str | None,
    value: Any,
    content: str,
    importance: float,
    confidence: float,
    sensitivity: Sensitivity | str,
    consent_status: ConsentStatus | str,
    source: str,
    status: MemoryStatus | str,
    expires_at: str | None,
) -> Memory:
    memory_id = new_id("mem")
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO memories (id, profile_id, scope, kind, category, canonical_key, subject, "
        "predicate, value_json, content, importance, confidence, sensitivity, consent_status, "
        "source, status, created_at, updated_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            memory_id,
            profile_id,
            _enum_value(scope),
            _enum_value(kind),
            category,
            canonical_key,
            subject,
            predicate,
            None if value is None else json.dumps(value, ensure_ascii=False),
            content,
            importance,
            confidence,
            _enum_value(sensitivity),
            _enum_value(consent_status),
            source,
            _enum_value(status),
            now,
            now,
            expires_at,
        ),
    )
    memory = get_memory(conn, memory_id)
    assert memory is not None
    return memory


def get_memory(conn: sqlite3.Connection, memory_id: str) -> Memory | None:
    row = conn.execute(f"SELECT {_COLUMNS} FROM memories WHERE id = ?", (memory_id,)).fetchone()
    return None if row is None else _row_to_memory(row)


def find_by_canonical_key(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    canonical_key: str,
    statuses: tuple[MemoryStatus | str, ...] = (MemoryStatus.ACTIVE, MemoryStatus.PENDING),
) -> Memory | None:
    """Recuerdo vigente de la clave canónica en el perfil (el más reciente si hubiera varios)."""
    if not statuses:
        return None
    marks = ", ".join("?" for _ in statuses)
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM memories WHERE profile_id = ? AND canonical_key = ? "
        f"AND status IN ({marks}) ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (profile_id, canonical_key, *(_enum_value(s) for s in statuses)),
    ).fetchone()
    return None if row is None else _row_to_memory(row)


def list_memories(
    conn: sqlite3.Connection,
    *,
    profile_id: str | None = None,
    status: MemoryStatus | str | None = None,
    category: str | None = None,
    kind: MemoryKind | str | None = None,
    scope: MemoryScope | str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Memory], int]:
    """Recuerdos más recientes primero. Devuelve (página, total con los filtros)."""
    filters = (
        ("profile_id", profile_id),
        ("status", _enum_value(status)),
        ("category", category),
        ("kind", _enum_value(kind)),
        ("scope", _enum_value(scope)),
    )
    clauses = [f"{column} = ?" for column, value in filters if value is not None]
    params: list[Any] = [value for _, value in filters if value is not None]
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = conn.execute(f"SELECT COUNT(*) FROM memories {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM memories {where} ORDER BY created_at DESC, rowid DESC "
        "LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return [_row_to_memory(row) for row in rows], total


def update_memory_fields(conn: sqlite3.Connection, memory_id: str, **fields: Any) -> Memory:
    """Actualiza campos permitidos y `updated_at`.

    KeyError si el recuerdo no existe; ValueError si algún campo no es editable.
    """
    unknown = set(fields) - _UPDATABLE
    if unknown:
        raise ValueError(f"Campos no actualizables: {sorted(unknown)}")
    sets: list[str] = ["updated_at = ?"]
    params: list[Any] = [utcnow_iso()]
    for name, value in fields.items():
        if name == "value":
            sets.append("value_json = ?")
            params.append(None if value is None else json.dumps(value, ensure_ascii=False))
        else:
            sets.append(f"{name} = ?")
            params.append(_enum_value(value))
    cursor = conn.execute(
        f"UPDATE memories SET {', '.join(sets)} WHERE id = ?", [*params, memory_id]
    )
    if cursor.rowcount == 0:
        raise KeyError(memory_id)
    memory = get_memory(conn, memory_id)
    assert memory is not None
    return memory


def set_status(conn: sqlite3.Connection, memory_id: str, status: MemoryStatus | str) -> Memory:
    return update_memory_fields(conn, memory_id, status=status)
