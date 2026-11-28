"""GET /graph (Sprint 3): nodos y aristas de la memoria, para la pantalla Memory Graph."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from memora.api.deps import DbDep
from memora.domain.models import GraphResponse
from memora.graph.builder import build_graph

router = APIRouter(tags=["graph"])


@router.get("/graph", response_model=GraphResponse, summary="Nodos/aristas filtrados por perfil")
def get_graph(
    conn: DbDep,
    profile_id: str | None = None,
    include_inactive: Annotated[
        bool, Query(description="Incluir recuerdos pendientes/archivados/expirados/sustituidos")
    ] = False,
    min_weight: Annotated[float, Query(ge=0, le=1)] = 0.0,
) -> GraphResponse:
    """Vista de gestión del propio usuario (como GET /memories). Sin `profile_id`, todos los
    perfiles; nunca aparece una arista cuyo extremo no esté en la respuesta."""
    return build_graph(
        conn, profile_id=profile_id, include_inactive=include_inactive, min_weight=min_weight
    )
