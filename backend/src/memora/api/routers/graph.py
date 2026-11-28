from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from memora.api.deps import NOT_IMPLEMENTED, not_implemented
from memora.domain.models import GraphResponse

router = APIRouter(tags=["graph"])


@router.get(
    "/graph",
    response_model=GraphResponse,
    responses=NOT_IMPLEMENTED,
    summary="Nodos/aristas filtrados por perfil",
)
def get_graph(
    profile_id: str | None = None,
    include_inactive: Annotated[
        bool, Query(description="Incluir recuerdos archivados/expirados/supersedidos")
    ] = False,
    min_weight: Annotated[float, Query(ge=0, le=1)] = 0.0,
) -> GraphResponse:
    not_implemented("Sprint 3")
