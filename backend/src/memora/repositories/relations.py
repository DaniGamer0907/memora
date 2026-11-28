"""Acceso SQL a `memory_relations` (grafo de recuerdos). Solo SQL: las reglas viven en graph/."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from memora.domain.ids import new_id

RELATED_TO = "related_to"
CO_USED_WITH = "co_used_with"
SUPERSEDES = "supersedes"
# Relaciones sin dirección de significado: se guardan una sola vez (ver canonical_pair).
SYMMETRIC_TYPES = frozenset({RELATED_TO, CO_USED_WITH})

_COLUMNS = (
    "id, source_memory_id, target_memory_id, relation_type, weight, created_at, last_reinforced_at"
)


@dataclass(frozen=True)
class Relation:
    id: str
    source_memory_id: str
    target_memory_id: str
    relation_type: str
    weight: float
    created_at: str
    last_reinforced_at: str | None

    def other(self, memory_id: str) -> str:
        """Extremo opuesto a `memory_id` (la arista es un par, no una flecha)."""
        if self.source_memory_id == memory_id:
            return self.target_memory_id
        return self.source_memory_id


def canonical_pair(source: str, target: str, relation_type: str) -> tuple[str, str]:
    """Orden de almacenamiento. Las simétricas van con el id menor como origen: así
    (A, B) y (B, A) son la misma fila y el índice único impide el duplicado."""
    if relation_type in SYMMETRIC_TYPES and target < source:
        return target, source
    return source, target


def _row_to_relation(row: sqlite3.Row) -> Relation:
    return Relation(**dict(row))


def get_relation(
    conn: sqlite3.Connection, source: str, target: str, relation_type: str
) -> Relation | None:
    stored_source, stored_target = canonical_pair(source, target, relation_type)
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM memory_relations "
        "WHERE source_memory_id = ? AND target_memory_id = ? AND relation_type = ?",
        (stored_source, stored_target, relation_type),
    ).fetchone()
    return None if row is None else _row_to_relation(row)


def create_relation(
    conn: sqlite3.Connection,
    source: str,
    target: str,
    relation_type: str,
    *,
    weight: float,
    now: str,
    reinforced: bool = False,
) -> tuple[Relation, bool]:
    """Crea la arista si no existe. Devuelve (arista, creada). Idempotente frente al índice único.

    `reinforced=True` fija `last_reinforced_at` (arista nacida de un uso). Sin él, el decaimiento
    se cuenta desde `created_at`.
    """
    stored_source, stored_target = canonical_pair(source, target, relation_type)
    cursor = conn.execute(
        "INSERT INTO memory_relations (id, source_memory_id, target_memory_id, relation_type, "
        "weight, created_at, last_reinforced_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (source_memory_id, target_memory_id, relation_type) DO NOTHING",
        (
            new_id("rel"),
            stored_source,
            stored_target,
            relation_type,
            weight,
            now,
            now if reinforced else None,
        ),
    )
    relation = get_relation(conn, stored_source, stored_target, relation_type)
    assert relation is not None
    return relation, cursor.rowcount == 1


def update_weight(
    conn: sqlite3.Connection, relation_id: str, *, weight: float, reinforced_at: str
) -> Relation:
    """Fija el peso tras un refuerzo y marca el instante. Requiere la escritura abierta."""
    conn.execute(
        "UPDATE memory_relations SET weight = ?, last_reinforced_at = ? WHERE id = ?",
        (weight, reinforced_at, relation_id),
    )
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM memory_relations WHERE id = ?", (relation_id,)
    ).fetchone()
    assert row is not None
    return _row_to_relation(row)


def list_touching(conn: sqlite3.Connection, memory_ids: Sequence[str]) -> list[Relation]:
    """Aristas que tocan a alguno de `memory_ids` (en cualquier extremo)."""
    if not memory_ids:
        return []
    marks = ", ".join("?" for _ in memory_ids)
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM memory_relations "
        f"WHERE source_memory_id IN ({marks}) OR target_memory_id IN ({marks}) "
        "ORDER BY id",
        [*memory_ids, *memory_ids],
    ).fetchall()
    return [_row_to_relation(row) for row in rows]


def list_for_graph(
    conn: sqlite3.Connection, *, profile_id: str | None, statuses: Sequence[str]
) -> list[Relation]:
    """Aristas cuyos DOS extremos están en `statuses` (y son del perfil, si se da).

    Filtrar por los dos extremos evita devolver aristas que apuntan fuera de la respuesta.
    """
    marks = ", ".join("?" for _ in statuses)
    clauses = [f"s.status IN ({marks})", f"t.status IN ({marks})"]
    params: list[Any] = [*statuses, *statuses]
    if profile_id is not None:
        clauses.append("s.profile_id = ?")
        clauses.append("t.profile_id = ?")
        params.extend([profile_id, profile_id])
    rows = conn.execute(
        "SELECT r.id, r.source_memory_id, r.target_memory_id, r.relation_type, r.weight, "
        "r.created_at, r.last_reinforced_at FROM memory_relations r "
        "JOIN memories s ON s.id = r.source_memory_id "
        "JOIN memories t ON t.id = r.target_memory_id "
        f"WHERE {' AND '.join(clauses)} ORDER BY r.weight DESC, r.id",
        params,
    ).fetchall()
    return [_row_to_relation(row) for row in rows]
