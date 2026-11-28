"""Activación de vecinos en la recuperación (estrategia C, P1 Sprint 3).

Los `seed_count` recuerdos mejor puntuados (solo por señal de consulta, sin grafo) propagan
activación a sus vecinos. El valor de un vecino es el peso EFECTIVO de la arista que lo une con
el mejor semilla (máximo, no suma): proporcional al peso, nunca mayor que 1.

Esto solo PROPONE candidatos. El llamador (retrieval.service) los admite únicamente si pasan
todos los filtros duros del perfil; un vecino excluido se descarta aquí sin más, sin contarlo.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from memora.graph.reinforcement import GraphParams, current_weight
from memora.repositories import relations as relations_repo


@dataclass(frozen=True)
class Activation:
    weight: float  # peso efectivo de la arista que transmite la activación, en (0, 1]
    relation_type: str
    seed_id: str  # id del recuerdo semilla que la transmite (nunca su contenido)


def neighbor_activation(
    conn: sqlite3.Connection,
    seed_ids: Sequence[str],
    *,
    now: datetime,
    params: GraphParams,
) -> dict[str, Activation]:
    """Vecino (id) -> mejor activación recibida de una semilla."""
    if not seed_ids:
        return {}
    seeds = set(seed_ids)
    best: dict[str, Activation] = {}
    for relation in relations_repo.list_touching(conn, list(seeds)):
        weight = current_weight(relation, now, params)
        if weight < params.min_edge_weight:
            continue
        for seed in {relation.source_memory_id, relation.target_memory_id} & seeds:
            neighbor = relation.other(seed)
            current = best.get(neighbor)
            if current is None or weight > current.weight:
                best[neighbor] = Activation(
                    weight=min(1.0, weight), relation_type=relation.relation_type, seed_id=seed
                )
    return best
