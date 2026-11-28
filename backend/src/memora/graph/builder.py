"""Nodos y aristas para `GET /graph` (P1, Sprint 3). Vista de gestión del propio usuario.

Estados (por defecto solo `active`):
- `include_inactive=True` añade `pending`, `archived`, `expired` y `superseded`.
- `deleted` nunca aparece: el borrado es físico (fila y aristas por CASCADE).
- Una arista solo se devuelve si AMBOS extremos están en la respuesta.

Etiqueta (`label`): el contenido truncado, salvo un dato pendiente que es sensible o espera
consentimiento: entonces una etiqueta genérica, para que la vista no muestre lo que aún no se ha
aprobado. Tamaño del nodo = `importance`; `access_count` es solo un dato adicional.

Pesos: el peso devuelto es el EFECTIVO en el instante de la petición (decaimiento al leer, ver
graph.reinforcement), así que cambia con el tiempo aunque nadie use la arista.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from memora.domain.enums import ConsentStatus, MemoryStatus, Sensitivity
from memora.domain.models import GraphEdge, GraphNode, GraphResponse, Memory
from memora.graph.reinforcement import DEFAULT_GRAPH_PARAMS, GraphParams, current_weight
from memora.repositories import memories as memories_repo
from memora.repositories import relations as relations_repo

DEFAULT_STATUSES = (MemoryStatus.ACTIVE.value,)
INACTIVE_STATUSES = (
    MemoryStatus.PENDING.value,
    MemoryStatus.ARCHIVED.value,
    MemoryStatus.EXPIRED.value,
    MemoryStatus.SUPERSEDED.value,
)
LABEL_MAX_CHARS = 80
WEIGHT_DECIMALS = 4  # presentación: el peso exacto sigue en la base; la respuesta lo redondea
PENDING_SENSITIVE_LABEL = "Dato sensible pendiente de consentimiento"


def _label(memory: Memory) -> str:
    if memory.status == MemoryStatus.PENDING and (
        memory.sensitivity != Sensitivity.NORMAL or memory.consent_status == ConsentStatus.PENDING
    ):
        return PENDING_SENSITIVE_LABEL
    text = " ".join(memory.content.split())
    if len(text) <= LABEL_MAX_CHARS:
        return text
    return text[: LABEL_MAX_CHARS - 1] + "…"


def _node(memory: Memory) -> GraphNode:
    return GraphNode(
        id=memory.id,
        label=_label(memory),
        profile_id=memory.profile_id,
        scope=memory.scope,
        kind=memory.kind,
        category=memory.category,
        importance=memory.importance,
        status=memory.status,
        access_count=memory.access_count,
    )


def build_graph(
    conn: sqlite3.Connection,
    *,
    profile_id: str | None = None,
    include_inactive: bool = False,
    min_weight: float = 0.0,
    now: datetime | None = None,
    params: GraphParams = DEFAULT_GRAPH_PARAMS,
) -> GraphResponse:
    moment = now or datetime.now(timezone.utc)
    statuses = DEFAULT_STATUSES + (INACTIVE_STATUSES if include_inactive else ())
    memories = memories_repo.list_for_graph(conn, profile_id=profile_id, statuses=statuses)
    nodes = [_node(memory) for memory in memories]
    node_ids = {memory.id for memory in memories}

    edges: list[GraphEdge] = []
    for relation in relations_repo.list_for_graph(conn, profile_id=profile_id, statuses=statuses):
        if relation.source_memory_id not in node_ids or relation.target_memory_id not in node_ids:
            continue
        weight = current_weight(relation, moment, params)
        if weight < min_weight:
            continue
        edges.append(
            GraphEdge(
                id=relation.id,
                source=relation.source_memory_id,
                target=relation.target_memory_id,
                relation_type=relation.relation_type,
                weight=round(weight, WEIGHT_DECIMALS),
                created_at=relation.created_at,
                last_reinforced_at=relation.last_reinforced_at,
            )
        )
    edges.sort(key=lambda edge: (-edge.weight, edge.id))
    return GraphResponse(nodes=nodes, edges=edges)
