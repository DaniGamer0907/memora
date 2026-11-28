"""Refuerzo por co-uso y decaimiento de las aristas del grafo (P1, Sprint 3).

Parámetros: todos en `GraphParams`, en un único sitio. Son hipótesis iniciales (docs/04: «no
afirmar que esta fórmula es óptima»); el benchmark las evalúa.

Decaimiento: se aplica AL LEER, no con un trabajo de mantenimiento. Es determinista y `now` es
inyectable. El peso guardado vale en el instante `last_reinforced_at` (o `created_at` si nunca se
reforzó); su valor efectivo en `now` es `w * exp(-lambda * dias)`. No se reescribe la fila hasta
el siguiente refuerzo, que parte del valor efectivo. Las aristas `supersedes` no decaen: son un
hecho (sustitución), no un uso.

Privacidad: los eventos llevan solo ids, tipo de relación y pesos.
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import combinations

from memora.domain.models import Memory, format_utc_timestamp
from memora.repositories import events as events_repo
from memora.repositories import relations as relations_repo
from memora.repositories.relations import CO_USED_WITH, SUPERSEDES, Relation


@dataclass(frozen=True)
class GraphParams:
    learning_rate: float = 0.2  # lr: new = min(1, old + lr * (1 - old))
    decay_per_day: float = 0.02  # lambda (1/día): vida media ≈ ln 2 / lambda ≈ 35 días
    related_initial_weight: float = 0.2  # related_to nace débil al ingerir el mismo mensaje
    co_use_min_score: float = 0.5  # score mínimo de cada recuerdo para contar como co-uso
    seed_count: int = 3  # recuerdos mejor puntuados que propagan activación a sus vecinos
    min_edge_weight: float = 0.05  # aristas con peso efectivo menor no activan vecinos


DEFAULT_GRAPH_PARAMS = GraphParams()


def _parse(stamp: str) -> datetime:
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def effective_weight(weight: float, anchor: str, now: datetime, params: GraphParams) -> float:
    """`w * exp(-lambda * dias)` desde `anchor`. Ancla futura (reloj desfasado): 0 días."""
    days = max(0.0, (now - _parse(anchor)).total_seconds() / 86400)
    return weight * math.exp(-params.decay_per_day * days)


def current_weight(relation: Relation, now: datetime, params: GraphParams) -> float:
    """Peso de la arista en `now`: el guardado si es `supersedes`, el decaído en el resto."""
    if relation.relation_type == SUPERSEDES:
        return relation.weight
    anchor = relation.last_reinforced_at or relation.created_at
    return effective_weight(relation.weight, anchor, now, params)


def reinforced_weight(old: float, learning_rate: float) -> float:
    """Regla de refuerzo: `min(1, old + lr * (1 - old))`. Nunca supera 1 ni baja de `old`."""
    return min(1.0, old + learning_rate * (1.0 - old))


def reinforce_co_use(
    conn: sqlite3.Connection,
    results: Sequence[tuple[Memory, float]],
    *,
    now: datetime,
    params: GraphParams = DEFAULT_GRAPH_PARAMS,
) -> int:
    """Refuerza `co_used_with` entre cada par de recuerdos devueltos JUNTOS con score ≥ umbral.

    Solo cuentan los resultados de la misma recuperación (no listados, no ingesta). Solo pares
    del mismo perfil: nunca se crea una arista entre perfiles. Hay que llamarla con la escritura
    abierta (`begin_write`), porque lee el peso y lo reescribe. Devuelve los pares reforzados.
    """
    now_iso = format_utc_timestamp(now)
    pertinent = [memory for memory, score in results if score >= params.co_use_min_score]
    reinforced = 0
    for first, second in combinations(pertinent, 2):
        if first.profile_id != second.profile_id:
            continue
        current = relations_repo.get_relation(conn, first.id, second.id, CO_USED_WITH)
        old = 0.0 if current is None else current_weight(current, now, params)
        new = reinforced_weight(old, params.learning_rate)
        if current is None:
            relations_repo.create_relation(
                conn, first.id, second.id, CO_USED_WITH, weight=new, now=now_iso, reinforced=True
            )
            event_type = "relation_created"
        else:
            relations_repo.update_weight(conn, current.id, weight=new, reinforced_at=now_iso)
            event_type = "relation_reinforced"
        events_repo.log_event(
            conn,
            event_type=event_type,
            profile_id=first.profile_id,
            memory_ids=[first.id, second.id],
            details={
                "relation_type": CO_USED_WITH,
                "weight_before": round(old, 4),
                "weight_after": round(new, 4),
            },
        )
        reinforced += 1
    return reinforced
