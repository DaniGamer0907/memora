from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from memora.api.deps import DbDep
from memora.domain.models import MAX_OFFSET, EventListResponse
from memora.lifecycle import service as lifecycle

router = APIRouter(tags=["events"])


@router.get(
    "/events",
    response_model=EventListResponse,
    summary="Actividad/auditoría",
)
def list_events(
    conn: DbDep,
    profile_id: str | None = None,
    event_type: str | None = None,
    memory_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> EventListResponse:
    items, total = lifecycle.list_events(
        conn,
        profile_id=profile_id,
        event_type=event_type,
        memory_id=memory_id,
        limit=limit,
        offset=offset,
    )
    return EventListResponse(items=items, total=total)
