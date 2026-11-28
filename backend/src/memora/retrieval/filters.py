"""Filtros duros previos al ranking (P1).

Se aplican antes de puntuar y no se compensan con score. Devuelven recuentos por motivo,
nunca contenido. Los recuerdos de otros perfiles (no compartidos) ni siquiera se cuentan:
su existencia tampoco se revela.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from memora.domain.enums import ConsentStatus, MemoryScope, MemoryStatus, Sensitivity
from memora.domain.models import AgentProfile, Memory
from memora.policy.engine import is_sensitive
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo

PENDING_APPROVAL = "pending_approval"
INACTIVE = "inactive"  # archivado o sustituido
EXPIRED = "expired"
CONSENT_MISSING = "consent_missing"
CATEGORY_NOT_ALLOWED = "category_not_allowed"

_VALID_CONSENT = (ConsentStatus.NOT_REQUIRED, ConsentStatus.GRANTED)


@dataclass
class FilterResult:
    allowed: list[Memory] = field(default_factory=list)
    exclusions: dict[str, int] = field(default_factory=dict)

    @property
    def blocked_count(self) -> int:
        return sum(self.exclusions.values())


def exclusion_reason(memory: Memory, profile: AgentProfile | None, now_iso: str) -> str | None:
    """Primer motivo que bloquea el recuerdo, o None si pasa. `profile=None`: sin politica.

    Se revalida con la política VIGENTE del perfil consultado (no con la del momento de guardarlo):
    - Consentimiento: si hoy la categoría o la sensibilidad guardada exigen consentimiento, debe
      estar `granted`, aunque el recuerdo se guardara como `not_required` antes de endurecer la
      política.
    - Vigencia: `expires_at` es el valor guardado. NO es retroactivo: bajar `retention_days` en
      la política solo afecta a recuerdos nuevos (o recalculados); los ya guardados conservan su
      `expires_at`. Es una decisión de producto, documentada aquí y en `policy.engine._expires_at`.
    """
    if memory.status == MemoryStatus.PENDING:
        return PENDING_APPROVAL
    if memory.status == MemoryStatus.EXPIRED:
        return EXPIRED
    if memory.status != MemoryStatus.ACTIVE:
        return INACTIVE
    if memory.expires_at is not None and memory.expires_at <= now_iso:
        return EXPIRED
    if memory.consent_status not in _VALID_CONSENT:
        return CONSENT_MISSING
    if profile is not None:
        policy = profile.policy
        if memory.category in policy.deny_categories or memory.category not in policy.allow_categories:
            return CATEGORY_NOT_ALLOWED
        if is_sensitive(policy, memory.category, memory.sensitivity) and (
            memory.consent_status != ConsentStatus.GRANTED
        ):
            return CONSENT_MISSING
    elif memory.sensitivity != Sensitivity.NORMAL and memory.consent_status != ConsentStatus.GRANTED:
        return CONSENT_MISSING
    return None


def _shared_by_owner(
    conn: sqlite3.Connection, memory: Memory, owners: dict[str, AgentProfile | None]
) -> bool:
    """Un `shared` de otro perfil solo es visible si su dueño AHORA lo permite y el dato no es
    sensible con la política del dueño. Si no, se trata como privado (no se cuenta ni se devuelve)."""
    if memory.profile_id not in owners:
        owners[memory.profile_id] = profiles_repo.get_profile(conn, memory.profile_id)
    owner = owners[memory.profile_id]
    return (
        owner is not None
        and owner.policy.allow_shared_scope
        and not is_sensitive(owner.policy, memory.category, memory.sensitivity)
    )


def apply_hard_filters(
    conn: sqlite3.Connection,
    profile: AgentProfile,
    *,
    now_iso: str,
    enforce_profile: bool = True,
) -> FilterResult:
    """Recuerdos que el perfil puede recuperar + recuento de excluidos por motivo.

    `enforce_profile=False` (solo benchmark, estrategia A) omite aislamiento por perfil,
    scope y politica de categorias; estado, vigencia y consentimiento se aplican siempre.
    """
    result = FilterResult()
    if enforce_profile:
        pool = memories_repo.list_for_retrieval(
            conn, profile_id=profile.id, include_shared=profile.policy.allow_shared_scope
        )
    else:
        pool = memories_repo.list_for_retrieval(conn, profile_id=None, include_shared=True)
    owners: dict[str, AgentProfile | None] = {}
    for memory in pool:
        if enforce_profile and memory.profile_id != profile.id:
            if memory.scope != MemoryScope.SHARED or not _shared_by_owner(conn, memory, owners):
                continue  # privado de otro perfil: ni se cuenta
        reason = exclusion_reason(memory, profile if enforce_profile else None, now_iso)
        if reason is None:
            result.allowed.append(memory)
        else:
            result.exclusions[reason] = result.exclusions.get(reason, 0) + 1
    return result
