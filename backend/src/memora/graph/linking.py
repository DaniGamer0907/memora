"""Creación de aristas con datos reales (P1, Sprint 3).

- `related_to` débil entre los recuerdos NUEVOS que nacen del mismo mensaje de ingesta (mismo
  perfil). Peso inicial `GraphParams.related_initial_weight`.
- `supersedes` (nuevo -> sustituido) al aprobarse un pendiente que sustituye al activo de su clave.

Nunca se llama con recuerdos denegados (no se guardan) ni con recuerdos de otro perfil. Hay que
llamarlas dentro de la escritura abierta de su servicio (ingestion / approve).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import datetime
from itertools import combinations

from memora.domain.models import format_utc_timestamp
from memora.graph.reinforcement import DEFAULT_GRAPH_PARAMS, GraphParams
from memora.repositories import events as events_repo
from memora.repositories import relations as relations_repo
from memora.repositories.relations import RELATED_TO, SUPERSEDES

# Peso de una sustitución: es un hecho del historial, no una co-ocurrencia estimada.
SUPERSEDES_WEIGHT = 1.0


def link_same_message(
    conn: sqlite3.Connection,
    memory_ids: Sequence[str],
    *,
    profile_id: str,
    now: datetime,
    params: GraphParams = DEFAULT_GRAPH_PARAMS,
) -> int:
    """`related_to` débil entre todos los pares de recuerdos creados por un mismo mensaje.

    Idempotente: un par que ya existe no cambia (no es un uso). Devuelve las aristas nuevas.
    """
    now_iso = format_utc_timestamp(now)
    created = 0
    for first, second in combinations(memory_ids, 2):
        _, was_created = relations_repo.create_relation(
            conn,
            first,
            second,
            RELATED_TO,
            weight=params.related_initial_weight,
            now=now_iso,
        )
        if was_created:
            created += 1
            events_repo.log_event(
                conn,
                event_type="relation_created",
                profile_id=profile_id,
                memory_ids=[first, second],
                details={
                    "relation_type": RELATED_TO,
                    "weight_after": round(params.related_initial_weight, 4),
                },
            )
    return created


def link_supersedes(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    new_id: str,
    old_id: str,
    now: datetime,
) -> None:
    """`supersedes`: el recuerdo aprobado (`new_id`) sustituye al activo anterior (`old_id`)."""
    _, was_created = relations_repo.create_relation(
        conn,
        new_id,
        old_id,
        SUPERSEDES,
        weight=SUPERSEDES_WEIGHT,
        now=format_utc_timestamp(now),
    )
    if was_created:
        events_repo.log_event(
            conn,
            event_type="relation_created",
            profile_id=profile_id,
            memory_ids=[new_id, old_id],
            details={"relation_type": SUPERSEDES, "weight_after": SUPERSEDES_WEIGHT},
        )
