"""Ingesta: candidatos -> política -> nuevo/duplicado/conflicto -> versionar (P1).

Privacidad: ni la conversación ni el contenido de datos sensibles/denegados se guardan en
`memory_events`; los eventos llevan solo ids, categoría, decisión y recuentos.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from memora.domain.enums import MemoryStatus, PolicyDecision
from memora.domain.models import IngestResponse, Memory, MemoryCandidate
from memora.extraction.base import ExtractedCandidate, Extractor
from memora.policy.engine import PolicyOutcome, can_activate, evaluate_candidate
from memora.repositories import events as events_repo
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo
from memora.repositories import versions as versions_repo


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


def _refresh_metadata(conn: sqlite3.Connection, existing: Memory, cand: ExtractedCandidate) -> None:
    """Duplicado: solo sube importancia/confianza si el candidato las trae mayores."""
    fields: dict[str, Any] = {}
    if cand.importance > existing.importance:
        fields["importance"] = cand.importance
    if cand.confidence > existing.confidence:
        fields["confidence"] = cand.confidence
    if fields:
        memories_repo.update_memory_fields(conn, existing.id, **fields)


def ingest(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    text: str,
    source: str,
    require_approval: bool,
    extractor: Extractor,
) -> IngestResponse:
    profile = profiles_repo.get_profile(conn, profile_id)
    if profile is None:
        raise ProfileNotFound(profile_id)

    candidates: list[MemoryCandidate] = []
    stored_ids: list[str] = []
    pending_ids: list[str] = []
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
        details = {"category": cand.category, "decision": outcome.decision.value}
        existing = (
            memories_repo.find_by_canonical_key(
                conn, profile_id=profile_id, canonical_key=cand.canonical_key
            )
            if cand.canonical_key
            else None
        )

        if (
            existing is not None
            and existing.value == cand.value
            and (existing.status == MemoryStatus.ACTIVE or not activate)
        ):
            # Mismo valor ya vigente (o ya pendiente): no se duplica.
            _refresh_metadata(conn, existing, cand)
            memory_id = existing.id
            counts["duplicate"] += 1
            if existing.status == MemoryStatus.PENDING:
                pending_ids.append(existing.id)
        elif existing is not None and (existing.status == MemoryStatus.PENDING or activate):
            # Valor distinto sobre un recuerdo vigente: se actualiza el mismo registro.
            fields: dict[str, Any] = {
                "value": cand.value,
                "content": cand.content,
                "importance": cand.importance,
                "confidence": cand.confidence,
                "expires_at": outcome.expires_at,
            }
            if existing.status == MemoryStatus.ACTIVE:
                versions_repo.add_version(
                    conn,
                    memory_id=existing.id,
                    previous_value=existing.value,
                    new_value=cand.value,
                    change_reason="Valor actualizado desde la ingesta",
                    source=source,
                )
            else:  # pendiente: puede activarse ahora (allow) o seguir pendiente
                fields["status"] = MemoryStatus.ACTIVE if activate else MemoryStatus.PENDING
                fields["consent_status"] = outcome.consent_status
            memories_repo.update_memory_fields(conn, existing.id, **fields)
            memory_id = existing.id
            if activate:
                counts["updated"] += 1
                stored_ids.append(existing.id)
                event_type = "memory_updated"
            else:
                counts["pending"] += 1
                pending_ids.append(existing.id)
                event_type = "memory_pending"
            events_repo.log_event(
                conn,
                event_type=event_type,
                profile_id=profile_id,
                memory_ids=[existing.id],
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
        candidates.append(_candidate_model(cand, outcome, memory_id))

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
    """Activa un recuerdo pendiente si la política lo permite (sensibles: exige consentimiento)."""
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

    # Nunca dos valores activos para la misma clave: el activo anterior queda sustituido
    # y su valor se conserva como versión del recuerdo aprobado.
    if memory.canonical_key:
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
                change_reason="Sustituye al recuerdo activo anterior al aprobarse",
                source=memory.source,
            )
            memories_repo.set_status(conn, previous.id, MemoryStatus.SUPERSEDED)

    approved = memories_repo.update_memory_fields(
        conn,
        memory.id,
        status=MemoryStatus.ACTIVE,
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
