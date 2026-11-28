"""Motor de politica: allowlist/denylist, sensibilidad, consentimiento, scope, TTL (P1).

Logica pura: sin SQL, sin HTTP, sin LLM. Los motivos (`reason`) nunca incluyen el
contenido del recuerdo, solo la categoria y el perfil de la regla aplicada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from memora.domain.enums import ConsentStatus, MemoryScope, PolicyDecision, Sensitivity
from memora.domain.models import ProfilePolicy

# Categorias de salud: su sensibilidad efectiva minima es health_sensitive.
_HEALTH_CATEGORIES = frozenset({"health", "allergy"})


@dataclass(frozen=True)
class PolicyOutcome:
    decision: PolicyDecision
    reason: str
    sensitivity: Sensitivity
    consent_status: ConsentStatus
    scope: MemoryScope
    expires_at: str | None


def _effective_sensitivity(
    policy: ProfilePolicy, category: str, sensitivity: Sensitivity
) -> Sensitivity:
    if category in _HEALTH_CATEGORIES:
        return Sensitivity.HEALTH_SENSITIVE
    if sensitivity == Sensitivity.NORMAL and category in policy.sensitive_categories_require_consent:
        return Sensitivity.SENSITIVE
    return sensitivity


def _expires_at(policy: ProfilePolicy, category: str, now: datetime | None) -> str | None:
    days = policy.retention_days.get(category)
    if days is None:
        return None
    base = now or datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    expiry = base.astimezone(timezone.utc) + timedelta(days=days)
    return expiry.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _scope(policy: ProfilePolicy, requested: MemoryScope, sensitive: bool) -> MemoryScope:
    if requested == MemoryScope.SHARED and policy.allow_shared_scope and not sensitive:
        return MemoryScope.SHARED
    return MemoryScope.PROFILE


def _denied(reason: str, sensitivity: Sensitivity) -> PolicyOutcome:
    return PolicyOutcome(
        decision=PolicyDecision.DENY,
        reason=reason,
        sensitivity=sensitivity,
        consent_status=ConsentStatus.NOT_REQUIRED,
        scope=MemoryScope.PROFILE,
        expires_at=None,
    )


def _check_category(
    policy: ProfilePolicy, category: str, sensitivity: Sensitivity
) -> tuple[Sensitivity, bool, PolicyOutcome | None]:
    """Devuelve (sensibilidad efectiva, es_sensible, denegacion o None)."""
    effective = _effective_sensitivity(policy, category, sensitivity)
    if category in policy.deny_categories:
        return effective, False, _denied(
            f"La categoria '{category}' esta excluida explicitamente por la politica del perfil.",
            effective,
        )
    if category not in policy.allow_categories:
        return effective, False, _denied(
            f"La categoria '{category}' no esta permitida por el perfil (denegado por defecto).",
            effective,
        )
    sensitive = (
        effective != Sensitivity.NORMAL or category in policy.sensitive_categories_require_consent
    )
    return effective, sensitive, None


def evaluate_candidate(
    policy: ProfilePolicy,
    *,
    category: str,
    sensitivity: Sensitivity = Sensitivity.NORMAL,
    requested_scope: MemoryScope = MemoryScope.PROFILE,
    require_approval: bool = False,
    now: datetime | None = None,
) -> PolicyOutcome:
    """Decide que hacer con un recuerdo candidato segun la politica del perfil."""
    effective, sensitive, denial = _check_category(policy, category, sensitivity)
    if denial is not None:
        return denial

    scope = _scope(policy, requested_scope, sensitive)
    expires_at = _expires_at(policy, category, now)

    if sensitive:
        return PolicyOutcome(
            decision=PolicyDecision.REQUIRE_CONSENT,
            reason=(
                f"La categoria '{category}' es sensible: requiere consentimiento explicito "
                "antes de guardarse."
            ),
            sensitivity=effective,
            consent_status=ConsentStatus.PENDING,
            scope=MemoryScope.PROFILE,
            expires_at=expires_at,
        )
    if require_approval:
        return PolicyOutcome(
            decision=PolicyDecision.REQUIRE_APPROVAL,
            reason=f"La categoria '{category}' esta permitida pero requiere aprobacion del usuario.",
            sensitivity=effective,
            consent_status=ConsentStatus.NOT_REQUIRED,
            scope=scope,
            expires_at=expires_at,
        )
    return PolicyOutcome(
        decision=PolicyDecision.ALLOW,
        reason=f"La categoria '{category}' esta permitida por el perfil.",
        sensitivity=effective,
        consent_status=ConsentStatus.NOT_REQUIRED,
        scope=scope,
        expires_at=expires_at,
    )


def can_activate(
    policy: ProfilePolicy,
    *,
    category: str,
    sensitivity: Sensitivity = Sensitivity.NORMAL,
    grant_consent: bool = False,
    requested_scope: MemoryScope = MemoryScope.PROFILE,
    now: datetime | None = None,
) -> PolicyOutcome:
    """Decide si un recuerdo pendiente puede pasar a activo al aprobarlo.

    ALLOW = activar (consent_status granted si era sensible). REQUIRE_CONSENT = sigue
    pendiente. DENY = la politica ya no lo permite. El TTL se cuenta desde `now`
    (momento de activacion).
    """
    effective, sensitive, denial = _check_category(policy, category, sensitivity)
    if denial is not None:
        return denial

    expires_at = _expires_at(policy, category, now)
    if sensitive and not grant_consent:
        return PolicyOutcome(
            decision=PolicyDecision.REQUIRE_CONSENT,
            reason=(
                f"La categoria '{category}' es sensible: sin consentimiento explicito "
                "el recuerdo sigue pendiente."
            ),
            sensitivity=effective,
            consent_status=ConsentStatus.PENDING,
            scope=MemoryScope.PROFILE,
            expires_at=expires_at,
        )
    if sensitive:
        return PolicyOutcome(
            decision=PolicyDecision.ALLOW,
            reason=f"Consentimiento explicito otorgado para la categoria sensible '{category}'.",
            sensitivity=effective,
            consent_status=ConsentStatus.GRANTED,
            scope=MemoryScope.PROFILE,
            expires_at=expires_at,
        )
    return PolicyOutcome(
        decision=PolicyDecision.ALLOW,
        reason=f"Aprobado: la categoria '{category}' esta permitida por el perfil.",
        sensitivity=effective,
        consent_status=ConsentStatus.NOT_REQUIRED,
        scope=_scope(policy, requested_scope, sensitive),
        expires_at=expires_at,
    )
