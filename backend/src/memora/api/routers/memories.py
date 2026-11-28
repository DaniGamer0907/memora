"""Contrato de /memories. Sin lógica todavía: cada endpoint responde 501."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from memora.api.deps import NOT_IMPLEMENTED, not_implemented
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

router = APIRouter(prefix="/memories", tags=["memories"], responses=NOT_IMPLEMENTED)


@router.get("", response_model=MemoryListResponse, summary="Buscar/listar con filtros")
def list_memories(
    profile_id: str | None = None,
    status: MemoryStatus | None = None,
    category: str | None = None,
    kind: MemoryKind | None = None,
    scope: MemoryScope | None = None,
    q: Annotated[str | None, Query(description="Búsqueda léxica sobre el contenido")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MemoryListResponse:
    not_implemented("Sprint 2")


@router.post(
    "/ingest",
    response_model=IngestResponse,
    summary="Extraer y proponer recuerdos desde texto",
)
def ingest(body: IngestRequest) -> IngestResponse:
    not_implemented("Sprint 1")


@router.post(
    "/retrieve",
    response_model=RetrieveResponse,
    summary="Recuperar recuerdos por perfil y consulta",
)
def retrieve(body: RetrieveRequest) -> RetrieveResponse:
    not_implemented("Sprint 2")


@router.post("/{memory_id}/approve", response_model=Memory, summary="Aprobar candidato pendiente")
def approve_memory(memory_id: str, body: ApproveRequest | None = None) -> Memory:
    not_implemented("Sprint 1")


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
