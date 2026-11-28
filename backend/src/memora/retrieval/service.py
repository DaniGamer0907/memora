"""Servicio de retrieval (P1): filtros duros -> candidatos lexicos -> score -> top-k.

Privacidad: el evento de auditoria lleva ids y recuentos; nunca el texto de la consulta
ni contenido de recuerdos. `exclusions` solo trae motivo + recuento.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from memora.domain.enums import RetrievalMode
from memora.domain.ids import utcnow_iso
from memora.domain.models import (
    ExclusionSummary,
    Memory,
    RetrievedMemory,
    RetrieveResponse,
)
from memora.repositories import events as events_repo
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo
from memora.retrieval import filters, lexical, scoring

EXCLUSION_LABELS = {
    filters.PENDING_APPROVAL: "pendiente de aprobación",
    filters.INACTIVE: "archivado o sustituido",
    filters.EXPIRED: "expirado",
    filters.CONSENT_MISSING: "sin consentimiento válido",
    filters.CATEGORY_NOT_ALLOWED: "categoría no permitida por la política del perfil",
}


class ProfileNotFound(LookupError):
    pass


@dataclass(frozen=True)
class RetrieveOptions:
    """Opciones internas (NO expuestas por la API: ahi siempre aplican todos los filtros).

    - `profile_filters=False`: estrategia A del benchmark, «memoria generica sin filtros de
      perfil» (sin aislamiento por perfil, scope ni politica de categorias; estado,
      vigencia y consentimiento se siguen aplicando).
    - `profile_relevance=False`: no usa el mapa consulta -> categorias (estrategia A).
    - `record_effects=False`: no actualiza access_count/last_accessed_at ni registra evento.
    - `use_graph`: reservado para el Sprint 3 (estrategia C); hoy se ignora.
    - `weights`, `min_score`, `now`: ajustables para benchmark y pruebas.
    """

    profile_filters: bool = True
    profile_relevance: bool = True
    record_effects: bool = True
    use_graph: bool = False
    weights: scoring.ScoreWeights = scoring.DEFAULT_WEIGHTS
    min_score: float = scoring.MIN_SCORE
    now: datetime | None = None

    @classmethod
    def strategy_a(cls) -> RetrieveOptions:
        """A: memoria generica sin filtros de perfil, sin efectos secundarios."""
        return cls(profile_filters=False, profile_relevance=False, record_effects=False)

    @classmethod
    def strategy_b(cls) -> RetrieveOptions:
        """B: con perfiles, sin grafo, sin efectos secundarios."""
        return cls(record_effects=False)


def _context_text(memories: list[RetrievedMemory]) -> str | None:
    if not memories:
        return None
    return "\n".join(f"- {item.memory.content}" for item in memories)


def retrieve(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    query: str,
    top_k: int | None = None,
    options: RetrieveOptions | None = None,
) -> RetrieveResponse:
    opts = options or RetrieveOptions()
    profile = profiles_repo.get_profile(conn, profile_id)
    if profile is None:
        raise ProfileNotFound(profile_id)
    policy = profile.policy
    limit = top_k if top_k is not None else policy.max_retrieval
    now = opts.now or datetime.now(timezone.utc)
    now_iso = now.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z"
    )

    # 1. Filtros duros: antes de cualquier ranking, no compensables con score.
    filtered = filters.apply_hard_filters(
        conn, profile, now_iso=now_iso, enforce_profile=opts.profile_filters
    )

    # 2. Candidatos: coincidencia lexical o categoria apuntada por la intencion.
    hits = lexical.lexical_hits(conn, query, filtered.allowed)
    intent = lexical.intent_categories(query) if opts.profile_relevance else {}

    # 3. Score. Sin senal de relevancia para la consulta no hay candidato.
    scored: list[tuple[Memory, RetrievedMemory]] = []
    for memory in filtered.allowed:
        hit = hits.get(memory.id)
        relevance = intent.get(memory.category, 0.0)
        if hit is None and relevance == 0.0:
            continue
        components = scoring.build_components(
            memory,
            lexical_similarity=hit.similarity if hit else 0.0,
            profile_relevance=relevance,
            policy=policy,
            now=now,
        )
        score = scoring.combine(components, opts.weights)
        if score < opts.min_score:
            continue
        reason = scoring.explain(memory, components, hit.matched_terms if hit else ())
        scored.append(
            (memory, RetrievedMemory(memory=memory, score=score, score_components=components, reason=reason))
        )

    # 4. Top-k (desempate estable: mas importante, luego mas reciente).
    scored.sort(key=lambda pair: (-pair[1].score, -pair[0].importance, pair[0].created_at))
    results = [item for _, item in scored[:limit]]

    if opts.record_effects:
        if results:
            memories_repo.record_access(conn, [r.memory.id for r in results], utcnow_iso())
            # La respuesta refleja el estado previo; los contadores nuevos se ven en la siguiente.
        events_repo.log_event(
            conn,
            event_type="retrieval",
            profile_id=profile_id,
            memory_ids=[r.memory.id for r in results],
            details={
                "mode": RetrievalMode.LEXICAL.value,
                "returned": len(results),
                "candidates": len(scored),
                "blocked_count": filtered.blocked_count,
                "exclusions": dict(filtered.exclusions),
                "top_k": limit,
            },
        )

    return RetrieveResponse(
        memories=results,
        retrieval_mode=RetrievalMode.LEXICAL,
        blocked_count=filtered.blocked_count,
        exclusions=[
            ExclusionSummary(reason=EXCLUSION_LABELS.get(reason, reason), count=count)
            for reason, count in filtered.exclusions.items()
        ],
        context_text=_context_text(results),
    )
