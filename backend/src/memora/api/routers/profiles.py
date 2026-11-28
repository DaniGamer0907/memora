from __future__ import annotations

import re
import sqlite3
import unicodedata

from fastapi import APIRouter, HTTPException, status

from memora.api.deps import DbDep
from memora.db.connection import begin_write
from memora.domain.ids import new_id
from memora.domain.models import AgentProfile, ProfileCreate, ProfilePolicy, ProfileUpdate
from memora.repositories import events as events_repo
from memora.repositories import profiles as profiles_repo

router = APIRouter(prefix="/profiles", tags=["profiles"])


def _slugify(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", folded.lower()).strip("_")[:60]


def _validate_policy(policy: ProfilePolicy) -> None:
    overlap = sorted(set(policy.allow_categories) & set(policy.deny_categories))
    if overlap:
        raise HTTPException(
            status_code=422,
            detail=f"Categorías a la vez en allow y deny: {', '.join(overlap)}",
        )


@router.get("", response_model=list[AgentProfile], summary="Listar perfiles")
def list_profiles(conn: DbDep) -> list[AgentProfile]:
    return profiles_repo.list_profiles(conn)


@router.post(
    "",
    response_model=AgentProfile,
    status_code=status.HTTP_201_CREATED,
    summary="Crear perfil",
)
def create_profile(body: ProfileCreate, conn: DbDep) -> AgentProfile:
    _validate_policy(body.policy)
    profile_id = _slugify(body.name) or new_id("profile")
    conflict = HTTPException(
        status_code=status.HTTP_409_CONFLICT, detail=f"Ya existe el perfil '{profile_id}'"
    )
    begin_write(conn)  # comprobar y crear sin que otra petición se cuele entre medias
    if profiles_repo.get_profile(conn, profile_id) is not None:
        raise conflict
    try:
        profile = profiles_repo.create_profile(
            conn,
            profile_id=profile_id,
            name=body.name,
            description=body.description,
            policy=body.policy,
        )
    except sqlite3.IntegrityError:  # red de seguridad: el ID ya existe
        raise conflict from None
    events_repo.log_event(conn, event_type="profile_created", profile_id=profile.id)
    return profile


@router.patch("/{profile_id}", response_model=AgentProfile, summary="Actualizar política")
def update_profile(profile_id: str, body: ProfileUpdate, conn: DbDep) -> AgentProfile:
    if body.policy is not None:
        _validate_policy(body.policy)
    profile = profiles_repo.update_profile(
        conn,
        profile_id,
        name=body.name,
        description=body.description,
        policy=body.policy,
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Perfil no encontrado")
    changed = sorted(body.model_dump(exclude_unset=True))
    events_repo.log_event(
        conn, event_type="profile_updated", profile_id=profile_id, details={"fields": changed}
    )
    return profile
