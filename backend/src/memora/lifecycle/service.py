"""Ciclo de vida: editar (versionado), archivar, eliminar, expirar y consultar auditoría (P1).

Privacidad: los eventos llevan solo ids, perfil, tipo, categoría, nombres de campos y el motivo
(recortado); nunca el contenido ni el valor de un recuerdo.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from memora.db.connection import begin_write, checkpoint_truncate
from memora.domain.enums import MemoryScope, MemoryStatus, PolicyDecision
from memora.domain.models import Memory, MemoryEvent, MemoryUpdate, MemoryVersion, parse_utc_timestamp
from memora.policy.engine import evaluate_candidate
from memora.repositories import events as events_repo
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo
from memora.repositories import versions as versions_repo

_MAX_REASON = 200
_EDITABLE_STATUSES = (MemoryStatus.PENDING, MemoryStatus.ACTIVE)
_ARCHIVABLE_STATUSES = (
    MemoryStatus.PENDING,
    MemoryStatus.ACTIVE,
    MemoryStatus.EXPIRED,
    MemoryStatus.SUPERSEDED,
)


class MemoryNotFound(LookupError):
    pass


class InvalidState(Exception):
    """El estado actual del recuerdo no admite la operación (HTTP 409)."""


class PolicyRefused(Exception):
    """La política del perfil no permite el cambio (HTTP 403)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class InvalidUpdate(ValueError):
    """Petición de edición sin cambios o incoherente (HTTP 422)."""


def _reason(text: str | None) -> str | None:
    if not text:
        return None
    return text.strip()[:_MAX_REASON] or None


def _get(conn: sqlite3.Connection, memory_id: str) -> Memory:
    memory = memories_repo.get_memory(conn, memory_id)
    if memory is None:
        raise MemoryNotFound(memory_id)
    return memory


def _is_expired(stored: str | None, now: datetime) -> bool:
    """`expires_at` ya vencido. Un valor corrupto cuenta como vencido: no se puede reabrir."""
    if stored is None:
        return False
    try:
        parsed = datetime.fromisoformat(stored.replace("Z", "+00:00"))
    except ValueError:
        return True
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed <= now


def _checked_expiry(conn: sqlite3.Connection, memory: Memory, requested: str, category: str) -> str:
    """Vigencia pedida con PATCH: solo puede ACORTAR la vigencia.

    - No reabre un recuerdo ya expirado (su `expires_at` actual ya ha vencido).
    - Debe ser futura: para expirar un recuerdo se usa archivar.
    - No supera el TTL que la política vigente da a la categoría, contado desde ahora.
    `requested` llega ya en UTC canónico (MemoryUpdate valida el formato).
    """
    now = datetime.now(timezone.utc)
    if _is_expired(memory.expires_at, now):
        raise PolicyRefused("El recuerdo ya expiró: no se puede ampliar su vigencia.")
    if parse_utc_timestamp(requested) <= now:
        raise InvalidUpdate("expires_at debe ser una fecha futura (para expirar, archiva el recuerdo).")
    profile = profiles_repo.get_profile(conn, memory.profile_id)
    if profile is None:
        raise MemoryNotFound(memory.profile_id)
    days = profile.policy.retention_days.get(category)
    if days is not None and parse_utc_timestamp(requested) > now + timedelta(days=days):
        raise PolicyRefused(
            f"La política del perfil limita la vigencia de '{category}' a {days} días desde ahora."
        )
    return requested


def _optimize_fts(conn: sqlite3.Connection) -> None:
    """Fusiona los segmentos del índice FTS5 para que no queden términos de filas borradas."""
    try:
        conn.execute("INSERT INTO memories_fts(memories_fts) VALUES ('optimize')")
    except sqlite3.OperationalError:  # sin FTS5 no hay índice que limpiar
        pass


def update_memory(conn: sqlite3.Connection, memory_id: str, body: MemoryUpdate) -> Memory:
    begin_write(conn)
    memory = _get(conn, memory_id)
    if memory.status not in _EDITABLE_STATUSES:
        raise InvalidState(memory.status.value)

    given = body.model_fields_set - {"change_reason"}
    if not given:
        raise InvalidUpdate("No hay campos que cambiar.")
    if "content" in given and body.content is None:
        raise InvalidUpdate("content no puede ser nulo.")

    fields: dict[str, Any] = {}
    changed: list[str] = []

    category_changes = body.category is not None and body.category != memory.category
    scope_changes = body.scope is not None and body.scope != memory.scope
    if category_changes or scope_changes:
        profile = profiles_repo.get_profile(conn, memory.profile_id)
        if profile is None:
            raise MemoryNotFound(memory.profile_id)
        new_category = body.category if body.category is not None else memory.category
        new_scope = body.scope if body.scope is not None else memory.scope
        # La sensibilidad actual se conserva como mínimo: no se rebaja moviendo de categoría.
        outcome = evaluate_candidate(
            profile.policy,
            category=new_category,
            sensitivity=memory.sensitivity,
            requested_scope=new_scope,
        )
        if outcome.decision == PolicyDecision.DENY:
            raise PolicyRefused(outcome.reason)
        if new_scope == MemoryScope.SHARED and outcome.scope != MemoryScope.SHARED:
            raise PolicyRefused(
                "El perfil no permite el ámbito compartido para este recuerdo "
                "(política del perfil o dato sensible)."
            )
        if (
            category_changes
            and outcome.decision == PolicyDecision.REQUIRE_CONSENT
            and memory.status == MemoryStatus.ACTIVE
        ):
            raise PolicyRefused(
                f"La categoría '{new_category}' exige consentimiento explícito: "
                "el recuerdo no puede moverse a ella sin pasar por la aprobación."
            )
        if category_changes:
            fields["category"] = new_category
            fields["sensitivity"] = outcome.sensitivity
            fields["expires_at"] = outcome.expires_at  # TTL recalculado
            changed.append("category")
        if scope_changes:
            fields["scope"] = outcome.scope
            changed.append("scope")

    if "expires_at" in given and body.expires_at is not None:
        category = body.category if body.category is not None else memory.category
        fields["expires_at"] = _checked_expiry(conn, memory, body.expires_at, category)
    for name in ("importance", "confidence"):
        if getattr(body, name) is not None and getattr(body, name) != getattr(memory, name):
            fields[name] = getattr(body, name)
            changed.append(name)
    if "expires_at" in given and body.expires_at is not None and "expires_at" not in changed:
        changed.append("expires_at")

    value_changes = "value" in given and body.value != memory.value
    content_changes = body.content is not None and body.content != memory.content
    if value_changes:
        fields["value"] = body.value
        changed.append("value")
    if content_changes:
        fields["content"] = body.content
        changed.append("content")
    if value_changes or content_changes:
        versions_repo.add_version(
            conn,
            memory_id=memory.id,
            previous_value=memory.value if value_changes else memory.content,
            new_value=body.value if value_changes else body.content,
            change_reason=_reason(body.change_reason) or "Edición manual",
            source="manual_edit",
        )
    elif fields and _reason(body.change_reason):
        # Motivo de una edición sin cambio de valor: se guarda en el historial, no en el evento.
        versions_repo.add_version(
            conn,
            memory_id=memory.id,
            previous_value=None,
            new_value=None,
            change_reason=_reason(body.change_reason),
            source="manual_edit",
        )

    if not fields:
        return memory
    updated = memories_repo.update_memory_fields(conn, memory.id, **fields)
    events_repo.log_event(
        conn,
        event_type="memory_edited",
        profile_id=memory.profile_id,
        memory_ids=[memory.id],
        details={
            "category": updated.category,
            "fields": sorted(changed),
            # Texto libre fuera de los eventos (privacidad): solo si hubo motivo.
            "has_reason": _reason(body.change_reason) is not None,
        },
    )
    return updated


def archive_memory(conn: sqlite3.Connection, memory_id: str, reason: str | None = None) -> Memory:
    """Archiva el recuerdo. Idempotente: si ya está archivado se devuelve tal cual."""
    begin_write(conn)
    memory = _get(conn, memory_id)
    if memory.status == MemoryStatus.ARCHIVED:
        return memory
    if memory.status not in _ARCHIVABLE_STATUSES:
        raise InvalidState(memory.status.value)
    archived = memories_repo.set_status(conn, memory.id, MemoryStatus.ARCHIVED)
    text = _reason(reason)
    if text:
        # El motivo vive en el historial del recuerdo (se borra con él), no en el evento.
        versions_repo.add_version(
            conn,
            memory_id=memory.id,
            previous_value=None,
            new_value=None,
            change_reason=f"Archivado: {text}",
            source="archive",
        )
    events_repo.log_event(
        conn,
        event_type="memory_archived",
        profile_id=memory.profile_id,
        memory_ids=[memory.id],
        details={
            "category": memory.category,
            "previous_status": memory.status.value,
            "has_reason": text is not None,
        },
    )
    return archived


def delete_memory(conn: sqlite3.Connection, memory_id: str) -> str:
    """Borrado definitivo: fila, versiones, relaciones (CASCADE) e índice FTS (trigger)."""
    begin_write(conn)
    memory = _get(conn, memory_id)
    memories_repo.hard_delete_memory(conn, memory.id)
    _optimize_fts(conn)
    events_repo.log_event(
        conn,
        event_type="memory_deleted",
        profile_id=memory.profile_id,
        memory_ids=[memory.id],
        details={"category": memory.category},
    )
    # secure_delete ya sobrescribe las páginas; el checkpoint vacía el WAL, que aún podría
    # conservar el texto. Se confirma aquí porque el checkpoint no admite transacción abierta.
    checkpoint_truncate(conn)
    return memory.id


def list_versions(conn: sqlite3.Connection, memory_id: str) -> list[MemoryVersion]:
    _get(conn, memory_id)
    return versions_repo.list_versions(conn, memory_id)


def expire_due(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """Marca como `expired` los recuerdos activos con `expires_at` vencido. Devuelve cuántos."""
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    now_iso = moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )
    due = memories_repo.list_due_for_expiry(conn, now_iso)
    for memory in due:
        memories_repo.set_status(conn, memory.id, MemoryStatus.EXPIRED)
        events_repo.log_event(
            conn,
            event_type="memory_expired",
            profile_id=memory.profile_id,
            memory_ids=[memory.id],
            details={"category": memory.category, "expires_at": memory.expires_at},
        )
    return len(due)


def list_events(
    conn: sqlite3.Connection,
    *,
    profile_id: str | None = None,
    event_type: str | None = None,
    memory_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[MemoryEvent], int]:
    """Eventos más recientes primero; `memory_id` filtra por los ids que cada evento referencia."""
    if memory_id is None:
        return events_repo.list_events(
            conn, profile_id=profile_id, event_type=event_type, limit=limit, offset=offset
        )
    clauses = [
        "EXISTS (SELECT 1 FROM json_each(memory_events.memory_ids_json) WHERE value = ?)"
    ]
    params: list[Any] = [memory_id]
    if profile_id is not None:
        clauses.append("profile_id = ?")
        params.append(profile_id)
    if event_type is not None:
        clauses.append("event_type = ?")
        params.append(event_type)
    where = " AND ".join(clauses)
    total = conn.execute(f"SELECT COUNT(*) FROM memory_events WHERE {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM memory_events WHERE {where} "
        "ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    items = [
        MemoryEvent(
            id=row["id"],
            profile_id=row["profile_id"],
            event_type=row["event_type"],
            memory_ids=json.loads(row["memory_ids_json"]) if row["memory_ids_json"] else [],
            details=json.loads(row["details_json"]) if row["details_json"] else {},
            created_at=row["created_at"],
        )
        for row in rows
    ]
    return items, total


__all__ = [
    "InvalidState",
    "InvalidUpdate",
    "MemoryNotFound",
    "PolicyRefused",
    "archive_memory",
    "delete_memory",
    "expire_due",
    "list_events",
    "list_versions",
    "update_memory",
]
