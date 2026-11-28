"""Contrato de /memories (Sprints 1-2). El listado con `q` usa la búsqueda léxica saneada."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status as http_status

from memora.api.deps import NOT_IMPLEMENTED, DbDep, SettingsDep, not_implemented
from memora.domain.enums import MemoryKind, MemoryScope, MemoryStatus
from memora.domain.models import (
    MAX_OFFSET,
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
from memora.lifecycle import service as lifecycle
from memora.repositories import memories as memories_repo
from memora.retrieval import lexical
from memora.retrieval import service as retrieval

router = APIRouter(prefix="/memories", tags=["memories"], responses=NOT_IMPLEMENTED)


@router.get("", response_model=MemoryListResponse, summary="Buscar/listar con filtros")
def list_memories(
    conn: DbDep,
    profile_id: str | None = None,
    status: MemoryStatus | None = None,
    category: str | None = None,
    kind: MemoryKind | None = None,
    scope: MemoryScope | None = None,
    q: Annotated[
        str | None, Query(max_length=200, description="Búsqueda léxica sobre el contenido")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> MemoryListResponse:
    """Listado de gestión del propio usuario (pantalla Memory Explorer).

    Decisión deliberada: sin `profile_id` lista los recuerdos de todos los perfiles, incluidos
    los pendientes. No es una vía de los agentes: el aislamiento entre perfiles y la política
    se aplican en `POST /memories/retrieve`, que es lo que consume un agente.
    """
    if q is not None:
        terms = lexical.tokenize_query(q)
        if not terms:  # solo símbolos/stopwords: sin términos no hay coincidencias
            return MemoryListResponse(items=[], total=0)
        items, total = memories_repo.search_memories(
            conn,
            match=lexical.build_match_query(terms),
            terms=terms,
            profile_id=profile_id,
            status=status,
            category=category,
            kind=kind,
            scope=scope,
            limit=limit,
            offset=offset,
        )
        return MemoryListResponse(items=items, total=total)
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
def retrieve(body: RetrieveRequest, conn: DbDep) -> RetrieveResponse:
    try:
        # Estrategia C (perfil + grafo) con efectos: el co-uso pertinente refuerza el grafo.
        return retrieval.retrieve(
            conn,
            profile_id=body.profile_id,
            query=body.query,
            top_k=body.top_k,
            options=retrieval.RetrieveOptions(use_graph=True),
        )
    except retrieval.ProfileNotFound:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Perfil no encontrado") from None


@router.post("/{memory_id}/approve", response_model=Memory, summary="Aprobar candidato pendiente")
def approve_memory(
    memory_id: str, conn: DbDep, body: ApproveRequest | None = None
) -> Memory:
    # Límite conocido (M6/B2): no hay autenticación, así que `grant_consent` lo declara el propio
    # cliente y un POST sin cuerpo no exige preflight CORS. La API solo escucha en loopback y
    # rechaza Host ajenos (TrustedHostMiddleware); un token de confirmación queda para más adelante.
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
def update_memory(memory_id: str, body: MemoryUpdate, conn: DbDep) -> Memory:
    try:
        return lifecycle.update_memory(conn, memory_id, body)
    except lifecycle.MemoryNotFound:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Recuerdo no encontrado") from None
    except lifecycle.InvalidState as exc:
        raise HTTPException(
            http_status.HTTP_409_CONFLICT, f"El recuerdo no es editable (estado: {exc})"
        ) from None
    except lifecycle.InvalidUpdate as exc:
        raise HTTPException(422, str(exc)) from None
    except lifecycle.PolicyRefused as exc:
        raise HTTPException(http_status.HTTP_403_FORBIDDEN, exc.reason) from None


@router.post("/{memory_id}/archive", response_model=Memory, summary="Archivar recuerdo")
def archive_memory(
    memory_id: str, conn: DbDep, body: ArchiveRequest | None = None
) -> Memory:
    """Idempotente: archivar un recuerdo ya archivado devuelve 200 sin cambios."""
    try:
        return lifecycle.archive_memory(conn, memory_id, body.reason if body else None)
    except lifecycle.MemoryNotFound:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Recuerdo no encontrado") from None
    except lifecycle.InvalidState as exc:
        raise HTTPException(
            http_status.HTTP_409_CONFLICT, f"El recuerdo no se puede archivar (estado: {exc})"
        ) from None


@router.delete("/{memory_id}", response_model=DeleteResponse, summary="Eliminar recuerdo")
def delete_memory(memory_id: str, conn: DbDep) -> DeleteResponse:
    try:
        return DeleteResponse(id=lifecycle.delete_memory(conn, memory_id))
    except lifecycle.MemoryNotFound:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Recuerdo no encontrado") from None


@router.get(
    "/{memory_id}/versions",
    response_model=MemoryVersionsResponse,
    summary="Historial de cambios",
)
def list_versions(memory_id: str, conn: DbDep) -> MemoryVersionsResponse:
    try:
        return MemoryVersionsResponse(
            memory_id=memory_id, versions=lifecycle.list_versions(conn, memory_id)
        )
    except lifecycle.MemoryNotFound:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "Recuerdo no encontrado") from None
