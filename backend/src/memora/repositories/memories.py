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
    "category",
    "scope",
    "sensitivity",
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


def list_due_for_expiry(conn: sqlite3.Connection, now_iso: str) -> list[Memory]:
    """Recuerdos activos con `expires_at` vencido (timestamps ISO UTC comparables como texto)."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM memories WHERE status = 'active' AND expires_at IS NOT NULL "
        "AND expires_at <= ? ORDER BY expires_at, rowid",
        (now_iso,),
    ).fetchall()
    return [_row_to_memory(row) for row in rows]


def hard_delete_memory(conn: sqlite3.Connection, memory_id: str) -> None:
    """Borra la fila; versiones y relaciones caen por CASCADE y el índice FTS por trigger."""
    cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
    if cursor.rowcount == 0:
        raise KeyError(memory_id)


# ---------------------------------------------------------------- retrieval (Sprint 2)


def _prefixed_columns() -> str:
    return ", ".join(f"m.{column.strip()}" for column in _COLUMNS.split(","))


def list_for_retrieval(
    conn: sqlite3.Connection, *, profile_id: str | None, include_shared: bool
) -> list[Memory]:
    """Recuerdos no eliminados candidatos a recuperación (los filtros duros los aplica retrieval).

    Con `profile_id`: los del perfil (+ los `shared` de otros perfiles si `include_shared`).
    Con `profile_id=None`: todos (solo la estrategia de benchmark sin perfiles).
    """
    if profile_id is None:
        where, params = "status <> 'deleted'", []
    elif include_shared:
        # De otros perfiles solo los compartidos ACTIVOS: un pendiente o archivado ajeno no debe
        # contarse en blocked_count/exclusions (revelaría su existencia).
        where = (
            "status <> 'deleted' AND (profile_id = ? OR (scope = 'shared' AND status = 'active'))"
        )
        params = [profile_id]
    else:
        where, params = "status <> 'deleted' AND profile_id = ?", [profile_id]
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM memories WHERE {where} ORDER BY created_at, rowid", params
    ).fetchall()
    return [_row_to_memory(row) for row in rows]


def fts_bm25(
    conn: sqlite3.Connection, match: str, memory_ids: list[str]
) -> dict[str, float] | None:
    """BM25 crudo (menor = mejor) de los `memory_ids` que casan con `match` (consulta ya saneada).

    None si el índice FTS5 no está disponible.
    """
    if not memory_ids:
        return {}
    try:
        rows = conn.execute(
            "SELECT memory_id, bm25(memories_fts) AS score FROM memories_fts "
            "WHERE memories_fts MATCH ? AND memory_id IN (SELECT value FROM json_each(?))",
            (match, json.dumps(memory_ids)),
        ).fetchall()
    except sqlite3.OperationalError:
        return None
    return {row["memory_id"]: row["score"] for row in rows}


def search_memories(
    conn: sqlite3.Connection,
    *,
    match: str,
    terms: list[str],
    profile_id: str | None = None,
    status: MemoryStatus | str | None = None,
    category: str | None = None,
    kind: MemoryKind | str | None = None,
    scope: MemoryScope | str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Memory], int]:
    """Listado filtrado con búsqueda léxica (`match` saneado para FTS5; `terms` para el respaldo)."""
    filters = (
        ("m.profile_id", profile_id),
        ("m.status", _enum_value(status)),
        ("m.category", category),
        ("m.kind", _enum_value(kind)),
        ("m.scope", _enum_value(scope)),
    )
    clauses = [f"{column} = ?" for column, value in filters if value is not None]
    params: list[Any] = [value for _, value in filters if value is not None]
    try:
        conn.execute("SELECT 1 FROM memories_fts LIMIT 1").fetchall()
        use_fts = True
    except sqlite3.OperationalError:
        use_fts = False
    if use_fts:
        source = "memories m JOIN memories_fts f ON f.memory_id = m.id"
        clauses.append("memories_fts MATCH ?")
        params.append(match)
        order = "bm25(memories_fts), m.rowid"
    else:
        source = "memories m"
        like = [f"lower(m.content) LIKE ? ESCAPE '\\'" for _ in terms]
        clauses.append(f"({' OR '.join(like)})")
        # Escape con `\` (ESCAPE '\'): se escapan también los comodines propios del LIKE.
        params.extend(
            "%" + t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            for t in terms
        )
        order = "m.created_at DESC, m.rowid DESC"
    where = f"WHERE {' AND '.join(clauses)}"
    total = conn.execute(f"SELECT COUNT(*) FROM {source} {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT {_prefixed_columns()} FROM {source} {where} ORDER BY {order} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    return [_row_to_memory(row) for row in rows], total


def record_access(conn: sqlite3.Connection, memory_ids: list[str], accessed_at: str) -> None:
    """Suma 1 a `access_count` y fija `last_accessed_at` (no toca `updated_at`)."""
    conn.executemany(
        "UPDATE memories SET access_count = access_count + 1, last_accessed_at = ? WHERE id = ?",
        [(accessed_at, memory_id) for memory_id in memory_ids],
    )


# ---------------------------------------------------------------- grafo (Sprint 3)


def list_for_graph(
    conn: sqlite3.Connection, *, profile_id: str | None, statuses: tuple[str, ...]
) -> list[Memory]:
    """Recuerdos en `statuses` para los nodos del grafo (más importantes primero)."""
    marks = ", ".join("?" for _ in statuses)
    clauses = [f"status IN ({marks})"]
    params: list[Any] = list(statuses)
    if profile_id is not None:
        clauses.append("profile_id = ?")
        params.append(profile_id)
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM memories WHERE {' AND '.join(clauses)} "
        "ORDER BY importance DESC, created_at, rowid",
        params,
    ).fetchall()
    return [_row_to_memory(row) for row in rows]
