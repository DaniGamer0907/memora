from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from memora.api.deps import NOT_IMPLEMENTED, not_implemented
from memora.domain.models import EventListResponse

router = APIRouter(tags=["events"])


@router.get(
    "/events",
    response_model=EventListResponse,
    responses=NOT_IMPLEMENTED,
    summary="Actividad/auditoría",
)
def list_events(
    profile_id: str | None = None,
    event_type: str | None = None,
    memory_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> EventListResponse:
    not_implemented("Sprint 2")
