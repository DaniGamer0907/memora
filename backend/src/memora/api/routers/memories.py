"""Contrato de /memories. Implementado: GET /memories, /ingest y /{id}/approve (Sprint 1).

El resto responde 501 hasta el Sprint 2. `q` (búsqueda léxica) responde 501 explícito en lugar
de ignorarse, para no devolver un listado sin filtrar que parezca un resultado de búsqueda.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status as http_status

from memora.api.deps import NOT_IMPLEMENTED, DbDep, SettingsDep, not_implemented
from memora.domain.enums import MemoryKind, MemoryScope, MemoryStatus
from memora.domain.models import (
    ApproveRequest,
    ArchiveRequest,
    DeleteResponse,
    IngestRequest,
    IngestResponse,
    Memory,
    MemoryListResponse,
    MemoryUpdate,
    MemoryVersionsResponse,
    RetrieveRequest,
    RetrieveResponse,
)

from memora.ingestion import service as ingestion
from memora.ingestion.extractors import get_extractor
from memora.repositories import memories as memories_repo

router = APIRouter(prefix="/memories", tags=["memories"], responses=NOT_IMPLEMENTED)


@router.get("", response_model=MemoryListResponse, summary="Buscar/listar con filtros")
def list_memories(
    conn: DbDep,
    profile_id: str | None = None,
    status: MemoryStatus | None = None,
    category: str | None = None,
    kind: MemoryKind | None = None,
    scope: MemoryScope | None = None,
    q: Annotated[str | None, Query(description="Búsqueda léxica sobre el contenido")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MemoryListResponse:
    if q is not None:
        not_implemented("Sprint 2 (parámetro q)")
    items, total = memories_repo.list_memories(
        conn,
        profile_id=profile_id,
        status=status,
        category=category,
        kind=kind,
        scope=scope,
        limit=limit,
        offset=offset,
    )
    return MemoryListResponse(items=items, total=total)


@router.post(
    "/ingest",
    response_model=IngestResponse,
    summary="Extraer y proponer recuerdos desde texto",
)
def ingest(body: IngestRequest, conn: DbDep, settings: SettingsDep) -> IngestResponse:
    try:
        return ingestion.ingest(
            conn,
            profile_id=body.profile_id,
            text=body.text,
            source=body.source,
            require_approval=body.require_approval,
            extractor=get_extractor(settings),
        )
    except ingestion.ProfileNotFound:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Perfil no encontrado") from None


@router.post(
    "/retrieve",
    response_model=RetrieveResponse,
    summary="Recuperar recuerdos por perfil y consulta",
)
def retrieve(body: RetrieveRequest) -> RetrieveResponse:
    not_implemented("Sprint 2")


@router.post("/{memory_id}/approve", response_model=Memory, summary="Aprobar candidato pendiente")
def approve_memory(
    memory_id: str, conn: DbDep, body: ApproveRequest | None = None
) -> Memory:
    try:
        return ingestion.approve(
            conn, memory_id, grant_consent=body.grant_consent if body else False
        )
    except ingestion.MemoryNotFound:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Recuerdo no encontrado") from None
    except ingestion.NotPending as exc:
        raise HTTPException(
            http_status.HTTP_409_CONFLICT, f"El recuerdo no está pendiente (estado: {exc})"
        ) from None
    except ingestion.ApprovalRefused as exc:
        # Sin consentimiento (o categoría ya denegada) el recuerdo sigue pendiente.
        raise HTTPException(http_status.HTTP_403_FORBIDDEN, exc.reason) from None


@router.patch("/{memory_id}", response_model=Memory, summary="Editar recuerdo")
def update_memory(memory_id: str, body: MemoryUpdate) -> Memory:
    not_implemented("Sprint 2")


@router.post("/{memory_id}/archive", response_model=Memory, summary="Archivar recuerdo")
def archive_memory(memory_id: str, body: ArchiveRequest | None = None) -> Memory:
    not_implemented("Sprint 2")


@router.delete("/{memory_id}", response_model=DeleteResponse, summary="Eliminar recuerdo")
def delete_memory(memory_id: str) -> DeleteResponse:
    not_implemented("Sprint 2")


@router.get(
    "/{memory_id}/versions",
    response_model=MemoryVersionsResponse,
    summary="Historial de cambios",
)
def list_versions(memory_id: str) -> MemoryVersionsResponse:
    not_implemented("Sprint 2")
