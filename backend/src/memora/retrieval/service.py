"""Servicio de retrieval (P1): filtros duros -> candidatos -> (grafo) -> score -> top-k -> efectos.

Estrategias del benchmark (docs/07): A sin perfiles, B con perfiles, C con perfiles y grafo.
La API (`POST /memories/retrieve`) usa C con efectos secundarios.

Privacidad: el evento de auditoria lleva ids y recuentos; nunca el texto de la consulta
ni contenido de recuerdos. `exclusions` solo trae motivo + recuento.

Grafo: los vecinos de los `seed_count` mejor puntuados (sin grafo) pueden entrar como candidatos
o subir de score, pero solo si pasan TODOS los filtros duros del perfil; los que no pasan se
descartan antes de activarse. Con `record_effects` el co-uso pertinente refuerza `co_used_with`.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from memora.db.connection import begin_write
from memora.domain.enums import RetrievalMode
from memora.domain.ids import utcnow_iso
from memora.domain.models import (
    ExclusionSummary,
    Memory,
    ProfilePolicy,
    RetrievedMemory,
    RetrieveResponse,
    ScoreComponents,
)
from memora.graph import activation as graph_activation
from memora.graph import reinforcement as graph_reinforcement
from memora.graph.reinforcement import DEFAULT_GRAPH_PARAMS, GraphParams
from memora.repositories import events as events_repo
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo
from memora.repositories.relations import CO_USED_WITH, RELATED_TO, SUPERSEDES
from memora.retrieval import filters, lexical, scoring

EXCLUSION_LABELS = {
    filters.PENDING_APPROVAL: "pendiente de aprobación",
    filters.INACTIVE: "archivado o sustituido",
    filters.EXPIRED: "expirado",
    filters.CONSENT_MISSING: "sin consentimiento válido",
    filters.CATEGORY_NOT_ALLOWED: "categoría no permitida por la política del perfil",
}

_RELATION_LABELS = {
    RELATED_TO: "relacionado",
    CO_USED_WITH: "usado junto con él",
    SUPERSEDES: "sustitución",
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
    - `record_effects=False`: no actualiza access_count/last_accessed_at, no refuerza el grafo
      y no registra evento.
    - `use_graph=True`: activación de vecinos (estrategia C).
    - `weights`, `min_score`, `now`, `graph_params`: ajustables para benchmark y pruebas.
    """

    profile_filters: bool = True
    profile_relevance: bool = True
    record_effects: bool = True
    use_graph: bool = False
    weights: scoring.ScoreWeights = scoring.DEFAULT_WEIGHTS
    min_score: float = scoring.MIN_SCORE
    now: datetime | None = None
    graph_params: GraphParams = DEFAULT_GRAPH_PARAMS

    @classmethod
    def strategy_a(cls) -> RetrieveOptions:
        """A: memoria generica sin filtros de perfil, sin efectos secundarios."""
        return cls(profile_filters=False, profile_relevance=False, record_effects=False)

    @classmethod
    def strategy_b(cls) -> RetrieveOptions:
        """B: con perfiles, sin grafo, sin efectos secundarios."""
        return cls(record_effects=False)

    @classmethod
    def strategy_c(cls) -> RetrieveOptions:
        """C: con perfiles y grafo (activación de vecinos), sin efectos secundarios."""
        return cls(use_graph=True, record_effects=False)


def _context_text(memories: list[RetrievedMemory]) -> str | None:
    if not memories:
        return None
    return "\n".join(f"- {item.memory.content}" for item in memories)


def _rate(
    memory: Memory,
    hit: lexical.LexicalHit | None,
    relevance: float,
    *,
    policy: ProfilePolicy,
    now: datetime,
    opts: RetrieveOptions,
    activation: graph_activation.Activation | None = None,
) -> tuple[ScoreComponents, float]:
    components = scoring.build_components(
        memory,
        lexical_similarity=hit.similarity if hit else 0.0,
        profile_relevance=relevance,
        policy=policy,
        now=now,
        graph_activation=activation.weight if activation else 0.0,
    )
    return components, scoring.combine(components, opts.weights)


def _graph_note(activation: graph_activation.Activation) -> str:
    label = _RELATION_LABELS.get(activation.relation_type, activation.relation_type)
    return (
        "vinculado en el grafo a un recuerdo recuperado "
        f"({label}, peso {activation.weight:.2f})"
    )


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
    allowed = {memory.id: memory for memory in filtered.allowed}

    # 2. Candidatos: coincidencia lexical o categoria apuntada por la intencion.
    hits = lexical.lexical_hits(conn, query, filtered.allowed)
    intent = lexical.intent_categories(query) if opts.profile_relevance else {}
    signal: dict[str, tuple[lexical.LexicalHit | None, float]] = {}
    for memory in filtered.allowed:
        hit = hits.get(memory.id)
        relevance = intent.get(memory.category, 0.0)
        if hit is None and relevance == 0.0:  # sin senal de relevancia no hay candidato
            continue
        signal[memory.id] = (hit, relevance)

    # 3. Grafo (C): semillas = mejores sin grafo; sus vecinos solo entran si son `allowed`.
    activation: dict[str, graph_activation.Activation] = {}
    graph_admitted = 0
    if opts.use_graph and signal:
        ranked = sorted(
            signal,
            key=lambda mid: -_rate(
                allowed[mid],
                signal[mid][0],
                signal[mid][1],
                policy=policy,
                now=now,
                opts=opts,
            )[1],
        )
        seeds = ranked[: opts.graph_params.seed_count]
        activation = graph_activation.neighbor_activation(
            conn, seeds, now=now, params=opts.graph_params
        )
        for neighbor_id in activation:
            if neighbor_id in signal or neighbor_id not in allowed:
                continue  # el grafo nunca introduce lo que los filtros excluyen
            signal[neighbor_id] = (None, intent.get(allowed[neighbor_id].category, 0.0))
            graph_admitted += 1

    # 4. Score. Sin senal de relevancia ni activación por grafo no hay candidato.
    scored: list[tuple[Memory, RetrievedMemory]] = []
    for memory_id, (hit, relevance) in signal.items():
        memory = allowed[memory_id]
        via_graph = activation.get(memory_id)
        components, score = _rate(
            memory, hit, relevance, policy=policy, now=now, opts=opts, activation=via_graph
        )
        if score < opts.min_score:
            continue
        reason = scoring.explain(
            memory,
            components,
            hit.matched_terms if hit else (),
            _graph_note(via_graph) if via_graph else None,
        )
        scored.append(
            (
                memory,
                RetrievedMemory(
                    memory=memory, score=score, score_components=components, reason=reason
                ),
            )
        )

    # 5. Top-k (desempate estable: mas importante, luego mas reciente).
    scored.sort(key=lambda pair: (-pair[1].score, -pair[0].importance, pair[0].created_at))
    results = [item for _, item in scored[:limit]]

    reinforced_pairs = 0
    if opts.record_effects:
        # Un solo bloque de escritura: el refuerzo lee y reescribe pesos, sin carreras entre
        # peticiones simultáneas (BEGIN IMMEDIATE; el commit lo hace get_db).
        begin_write(conn)
        if results:
            memories_repo.record_access(conn, [r.memory.id for r in results], utcnow_iso())
            # La respuesta refleja el estado previo; los contadores nuevos se ven en la siguiente.
        reinforced_pairs = graph_reinforcement.reinforce_co_use(
            conn,
            [(r.memory, r.score) for r in results],
            now=now,
            params=opts.graph_params,
        )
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
                "graph_admitted": graph_admitted,
                "reinforced_pairs": reinforced_pairs,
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
