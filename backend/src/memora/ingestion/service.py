"""Ingesta: candidatos -> política -> nuevo/duplicado/actualización/pendiente -> versionar (P1).

Privacidad: ni la conversación ni el contenido de datos sensibles/denegados se guardan en
`memory_events`; los eventos llevan solo ids, categoría, decisión y recuentos.

Comportamiento con recuerdos de la misma clave canónica en el perfil. A = activo, P = pendiente
(como mucho uno de cada estado por clave: índice único). `allow` es la decisión ALLOW de la
política; `require_*` son REQUIRE_APPROVAL y REQUIRE_CONSENT.

| Existe        | Valor del candidato | Decisión   | Resultado                                                    |
|---------------|---------------------|------------|--------------------------------------------------------------|
| A             | igual a A           | cualquiera | duplicado: A no cambia                                       |
| P             | igual a P           | cualquiera | duplicado: P sigue pendiente (requires_confirmation)         |
| A y P         | igual a A           | cualquiera | duplicado de A; P intacto                                    |
| A y P         | igual a P           | cualquiera | duplicado de P; A intacto                                    |
| A             | distinto            | allow      | A se actualiza (versión con el valor anterior)               |
| A             | distinto            | require_*  | nuevo P que convive con A hasta aprobarse                    |
| P             | distinto            | allow      | P se actualiza con el valor nuevo y SIGUE pendiente          |
| P             | distinto            | require_*  | P se actualiza con el valor nuevo y sigue pendiente          |
| A y P         | distinto de ambos   | allow      | A se actualiza; P intacto                                    |
| A y P         | distinto de ambos   | require_*  | P se actualiza; A intacto                                    |
| ninguno       | -                   | allow      | nuevo activo                                                 |
| ninguno       | -                   | require_*  | nuevo pendiente                                              |
| cualquiera    | -                   | deny       | no se guarda (solo categoría, decisión y motivo)             |

Reglas que cruzan la tabla:
- Un pendiente solo pasa a activo mediante `approve`. Si la política ahora permite el candidato
  (allow) y cae en un pendiente, el candidato se devuelve como `require_approval`.
- La sensibilidad nunca baja: un pendiente guarda el máximo entre la suya y la del candidato.
  Su `consent_status` es `pending` mientras esa sensibilidad no sea normal, y `not_required` si no.
- Un activo no cambia de sensibilidad ni de consentimiento al ingerir (solo valor, contenido,
  importancia, confianza y vigencia).

Grafo (Sprint 3, graph.linking): los recuerdos NUEVOS de un mismo mensaje quedan unidos por un
`related_to` débil (los duplicados y las actualizaciones no crean aristas). Al aprobar, el
pendiente que sustituye al activo crea `supersedes` hacia él.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

from memora.db.connection import begin_write
from memora.domain.enums import ConsentStatus, MemoryStatus, PolicyDecision, Sensitivity
from memora.domain.models import IngestResponse, Memory, MemoryCandidate
from memora.extraction.base import ExtractedCandidate, Extractor
from memora.graph import linking
from memora.graph.reinforcement import DEFAULT_GRAPH_PARAMS, GraphParams
from memora.policy.engine import PolicyOutcome, can_activate, evaluate_candidate
from memora.repositories import events as events_repo
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo
from memora.repositories import versions as versions_repo

# Mismo texto que quedó en las versiones antiguas: connection._migrate_version_origin lo reconoce.
SUBSTITUTION_REASON = "Sustituye al recuerdo activo anterior al aprobarse"

_SENSITIVITY_RANK = {
    Sensitivity.NORMAL: 0,
    Sensitivity.SENSITIVE: 1,
    Sensitivity.HEALTH_SENSITIVE: 2,
}


class ProfileNotFound(LookupError):
    pass


class MemoryNotFound(LookupError):
    pass


class NotPending(Exception):
    """El recuerdo no está en estado `pending`."""


class ApprovalRefused(Exception):
    """La política no permite activar el recuerdo (falta consentimiento o categoría denegada)."""

    def __init__(self, decision: PolicyDecision, reason: str) -> None:
        super().__init__(reason)
        self.decision = decision
        self.reason = reason


def _candidate_model(
    cand: ExtractedCandidate, outcome: PolicyOutcome, memory_id: str | None
) -> MemoryCandidate:
    if outcome.decision == PolicyDecision.DENY:
        # Privacidad: de lo denegado solo se devuelve categoría, decisión y motivo.
        return MemoryCandidate(
            category=cand.category,
            importance=cand.importance,
            confidence=cand.confidence,
            sensitivity=outcome.sensitivity,
            policy_decision=outcome.decision,
            reason=outcome.reason,
        )
    return MemoryCandidate(
        canonical_key=cand.canonical_key,
        content=cand.content,
        category=cand.category,
        kind=cand.kind,
        subject=cand.subject,
        predicate=cand.predicate,
        value=cand.value,
        importance=cand.importance,
        confidence=cand.confidence,
        sensitivity=outcome.sensitivity,
        policy_decision=outcome.decision,
        reason=outcome.reason,
        memory_id=memory_id,
    )


def _held_for_approval(cand: ExtractedCandidate, outcome: PolicyOutcome) -> PolicyOutcome:
    """Candidato que la política permite pero que queda pendiente: se reporta como aprobación."""
    return replace(
        outcome,
        decision=PolicyDecision.REQUIRE_APPROVAL,
        reason=(
            f"La categoria '{cand.category}' esta permitida, pero el recuerdo pendiente solo se "
            "activa con aprobacion explicita."
        ),
    )


def _max_sensitivity(stored: Sensitivity, incoming: Sensitivity) -> Sensitivity:
    return stored if _SENSITIVITY_RANK[stored] >= _SENSITIVITY_RANK[incoming] else incoming


def _refresh_metadata(conn: sqlite3.Connection, existing: Memory, cand: ExtractedCandidate) -> None:
    """Duplicado: solo sube importancia/confianza si el candidato las trae mayores."""
    fields: dict[str, Any] = {}
    if cand.importance > existing.importance:
        fields["importance"] = cand.importance
    if cand.confidence > existing.confidence:
        fields["confidence"] = cand.confidence
    if fields:
        memories_repo.update_memory_fields(conn, existing.id, **fields)


def _vigente(
    conn: sqlite3.Connection, profile_id: str, canonical_key: str | None, status: MemoryStatus
) -> Memory | None:
    if not canonical_key:
        return None
    return memories_repo.find_by_canonical_key(
        conn, profile_id=profile_id, canonical_key=canonical_key, statuses=(status,)
    )


def _update_pending(
    conn: sqlite3.Connection, pending: Memory, cand: ExtractedCandidate, outcome: PolicyOutcome
) -> None:
    """Actualiza el valor de un pendiente. Nunca lo activa ni le rebaja la sensibilidad."""
    sensitivity = _max_sensitivity(pending.sensitivity, outcome.sensitivity)
    consent = (
        ConsentStatus.PENDING if sensitivity != Sensitivity.NORMAL else ConsentStatus.NOT_REQUIRED
    )
    memories_repo.update_memory_fields(
        conn,
        pending.id,
        value=cand.value,
        content=cand.content,
        importance=cand.importance,
        confidence=cand.confidence,
        expires_at=outcome.expires_at,
        sensitivity=sensitivity,
        consent_status=consent,
    )


def _supersede_active(conn: sqlite3.Connection, memory: Memory) -> None:
    """Al aprobar `memory`, el activo de su clave pasa a `superseded` (nunca dos activos).

    El valor anterior se registra en el historial de `memory` como copia atada al activo
    sustituido (`source_memory_id`): si ese activo se borra, la copia desaparece con él, y si se
    borra `memory`, su historial entero desaparece en cascada. El historial de `memory` sigue
    mostrando de dónde viene el cambio mientras el sustituido exista.
    """
    if not memory.canonical_key:
        return
    previous = memories_repo.find_by_canonical_key(
        conn,
        profile_id=memory.profile_id,
        canonical_key=memory.canonical_key,
        statuses=(MemoryStatus.ACTIVE,),
    )
    if previous is not None and previous.id != memory.id:
        versions_repo.add_version(
            conn,
            memory_id=memory.id,
            previous_value=previous.value,
            new_value=memory.value,
            change_reason=SUBSTITUTION_REASON,
            source=memory.source,
            source_memory_id=previous.id,
        )
        memories_repo.set_status(conn, previous.id, MemoryStatus.SUPERSEDED)
        linking.link_supersedes(
            conn,
            profile_id=memory.profile_id,
            new_id=memory.id,
            old_id=previous.id,
            now=datetime.now(timezone.utc),
        )


def ingest(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    text: str,
    source: str,
    require_approval: bool,
    extractor: Extractor,
    graph_params: GraphParams = DEFAULT_GRAPH_PARAMS,
) -> IngestResponse:
    """Procesa un texto. Ver la tabla del módulo para el resultado según lo que ya exista."""
    begin_write(conn)  # leer-y-luego-escribir sin carreras entre ingestas concurrentes
    profile = profiles_repo.get_profile(conn, profile_id)
    if profile is None:
        raise ProfileNotFound(profile_id)

    candidates: list[MemoryCandidate] = []
    stored_ids: list[str] = []
    pending_ids: list[str] = []
    born_ids: list[str] = []  # recuerdos NUEVOS de este mensaje (para enlazarlos en el grafo)
    counts = {"created": 0, "updated": 0, "duplicate": 0, "pending": 0, "denied": 0}

    extracted = extractor.extract(text)
    for cand in extracted:
        outcome = evaluate_candidate(
            profile.policy,
            category=cand.category,
            sensitivity=cand.sensitivity,
            require_approval=require_approval,
        )

        if outcome.decision == PolicyDecision.DENY:
            counts["denied"] += 1
            events_repo.log_event(
                conn,
                event_type="memory_denied",
                profile_id=profile_id,
                details={"category": cand.category, "decision": outcome.decision.value},
            )
            candidates.append(_candidate_model(cand, outcome, None))
            continue

        activate = outcome.decision == PolicyDecision.ALLOW
        reported = outcome
        details = {"category": cand.category, "decision": outcome.decision.value}
        active = _vigente(conn, profile_id, cand.canonical_key, MemoryStatus.ACTIVE)
        pending = _vigente(conn, profile_id, cand.canonical_key, MemoryStatus.PENDING)

        if active is not None and active.value == cand.value:
            _refresh_metadata(conn, active, cand)
            memory_id = active.id
            counts["duplicate"] += 1
        elif pending is not None and pending.value == cand.value:
            _refresh_metadata(conn, pending, cand)
            memory_id = pending.id
            counts["duplicate"] += 1
            pending_ids.append(pending.id)
            if activate:
                reported = _held_for_approval(cand, outcome)
        elif activate and active is not None:
            versions_repo.add_version(
                conn,
                memory_id=active.id,
                previous_value=active.value,
                new_value=cand.value,
                change_reason="Valor actualizado desde la ingesta",
                source=source,
            )
            memories_repo.update_memory_fields(
                conn,
                active.id,
                value=cand.value,
                content=cand.content,
                importance=cand.importance,
                confidence=cand.confidence,
                expires_at=outcome.expires_at,
            )
            memory_id = active.id
            counts["updated"] += 1
            stored_ids.append(active.id)
            events_repo.log_event(
                conn,
                event_type="memory_updated",
                profile_id=profile_id,
                memory_ids=[active.id],
                details=details,
            )
        elif pending is not None:
            _update_pending(conn, pending, cand, outcome)
            memory_id = pending.id
            counts["pending"] += 1
            pending_ids.append(pending.id)
            if activate:
                reported = _held_for_approval(cand, outcome)
            events_repo.log_event(
                conn,
                event_type="memory_pending",
                profile_id=profile_id,
                memory_ids=[pending.id],
                details=details,
            )
        else:
            # Nuevo. Si hay un activo con otro valor y esto requiere aprobación, convive como
            # pendiente hasta aprobarse (entonces sustituye al activo).
            created = memories_repo.insert_memory(
                conn,
                profile_id=profile_id,
                scope=outcome.scope,
                kind=cand.kind,
                category=cand.category,
                canonical_key=cand.canonical_key,
                subject=cand.subject,
                predicate=cand.predicate,
                value=cand.value,
                content=cand.content,
                importance=cand.importance,
                confidence=cand.confidence,
                sensitivity=outcome.sensitivity,
                consent_status=outcome.consent_status,
                source=source,
                status=MemoryStatus.ACTIVE if activate else MemoryStatus.PENDING,
                expires_at=outcome.expires_at,
            )
            memory_id = created.id
            born_ids.append(created.id)
            if activate:
                counts["created"] += 1
                stored_ids.append(created.id)
                event_type = "memory_created"
            else:
                counts["pending"] += 1
                pending_ids.append(created.id)
                event_type = "memory_pending"
            events_repo.log_event(
                conn,
                event_type=event_type,
                profile_id=profile_id,
                memory_ids=[created.id],
                details=details,
            )
        candidates.append(_candidate_model(cand, reported, memory_id))

    linking.link_same_message(
        conn,
        born_ids,
        profile_id=profile_id,
        now=datetime.now(timezone.utc),
        params=graph_params,
    )
    events_repo.log_event(
        conn,
        event_type="ingest",
        profile_id=profile_id,
        details={"extractor": extractor.name, "extracted": len(extracted), **counts},
    )
    return IngestResponse(
        candidates=candidates,
        stored_ids=stored_ids,
        requires_confirmation=pending_ids,
        extractor=extractor.name,
        is_test_extractor=extractor.is_test,
    )


def approve(conn: sqlite3.Connection, memory_id: str, *, grant_consent: bool) -> Memory:
    """Activa un recuerdo pendiente si la política lo permite (sensibles: exige consentimiento).

    Es la ÚNICA vía que convierte un pendiente en activo. Sustituye al activo de su clave.
    """
    begin_write(conn)
    memory = memories_repo.get_memory(conn, memory_id)
    if memory is None:
        raise MemoryNotFound(memory_id)
    if memory.status != MemoryStatus.PENDING:
        raise NotPending(memory.status.value)
    profile = profiles_repo.get_profile(conn, memory.profile_id)
    if profile is None:
        raise ProfileNotFound(memory.profile_id)

    outcome = can_activate(
        profile.policy,
        category=memory.category,
        sensitivity=memory.sensitivity,
        grant_consent=grant_consent,
        requested_scope=memory.scope,
    )
    if outcome.decision != PolicyDecision.ALLOW:
        raise ApprovalRefused(outcome.decision, outcome.reason)

    _supersede_active(conn, memory)

    # Activación condicional: si otra petición ya la aprobó, no se duplica el evento.
    cursor = conn.execute(
        "UPDATE memories SET status = 'active' WHERE id = ? AND status = 'pending'", (memory.id,)
    )
    if cursor.rowcount != 1:
        raise NotPending(MemoryStatus.ACTIVE.value)
    approved = memories_repo.update_memory_fields(
        conn,
        memory.id,
        consent_status=outcome.consent_status,
        expires_at=outcome.expires_at,
    )
    events_repo.log_event(
        conn,
        event_type="memory_approved",
        profile_id=memory.profile_id,
        memory_ids=[memory.id],
        details={
            "category": memory.category,
            "decision": outcome.decision.value,
            "consent_granted": grant_consent,
        },
    )
    return approved
