from __future__ import annotations

from fastapi import APIRouter, status

from memora.api.deps import NOT_IMPLEMENTED, DbDep, not_implemented
from memora.domain.models import AgentProfile, ProfileCreate, ProfileUpdate
from memora.repositories import profiles as profiles_repo

router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.get("", response_model=list[AgentProfile], summary="Listar perfiles")
def list_profiles(conn: DbDep) -> list[AgentProfile]:
    return profiles_repo.list_profiles(conn)


@router.post(
    "",
    response_model=AgentProfile,
    status_code=status.HTTP_201_CREATED,
    responses=NOT_IMPLEMENTED,
    summary="Crear perfil",
)
def create_profile(body: ProfileCreate) -> AgentProfile:
    not_implemented("Sprint 1")


@router.patch(
    "/{profile_id}",
    response_model=AgentProfile,
    responses=NOT_IMPLEMENTED,
    summary="Actualizar política",
)
def update_profile(profile_id: str, body: ProfileUpdate) -> AgentProfile:
    not_implemented("Sprint 1")
