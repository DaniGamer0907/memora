"""Scoring y explicacion del ranking (P1). Formula de docs/04, pesos en un solo sitio."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

from memora.domain.enums import MemoryKind
from memora.domain.models import Memory, ProfilePolicy, ScoreComponents

# Recuerdos episodicos sin TTL: vida media de la relevancia temporal (dias).
EPISODIC_HALF_LIFE_DAYS = 60.0
# Un dato con TTL pierde la mitad de su recencia a mitad de vida.
TTL_HALF_LIFE_FRACTION = 0.5
# Usos a partir de los cuales access_count satura.
USAGE_SATURATION = 20


@dataclass(frozen=True)
class ScoreWeights:
    """Pesos del score. Hipotesis inicial (docs/04): ajustar con el benchmark. Suman 1.0."""

    semantic: float = 0.35  # sin embeddings, este peso pasa a `lexical`
    profile_relevance: float = 0.20
    importance: float = 0.15
    confidence: float = 0.10
    recency: float = 0.10
    graph_activation: float = 0.07  # activación de vecinos del grafo (estrategia C)
    usage_frequency: float = 0.03  # peso bajo: nunca domina la importancia

    def total(self) -> float:
        return (
            self.semantic
            + self.profile_relevance
            + self.importance
            + self.confidence
            + self.recency
            + self.graph_activation
            + self.usage_frequency
        )


DEFAULT_WEIGHTS = ScoreWeights()
# Por debajo de este score un candidato con alguna senal de relevancia no se devuelve.
MIN_SCORE = 0.30


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def recency(memory: Memory, policy: ProfilePolicy | None, now: datetime) -> float:
    """1.0 para datos estables (sin TTL); decae con la edad segun el TTL de su categoria."""
    ttl = policy.retention_days.get(memory.category) if policy else None
    if ttl:
        half_life = ttl * TTL_HALF_LIFE_FRACTION
    elif memory.kind == MemoryKind.EPISODIC:
        half_life = EPISODIC_HALF_LIFE_DAYS
    else:
        return 1.0
    updated = _parse(memory.updated_at) or now
    age_days = max(0.0, (now - updated).total_seconds() / 86400)
    return _clamp(0.5 ** (age_days / half_life))


def usage_frequency(access_count: int) -> float:
    """Saturacion logaritmica: 0 usos -> 0, USAGE_SATURATION o mas -> 1."""
    return _clamp(math.log1p(max(0, access_count)) / math.log1p(USAGE_SATURATION))


def build_components(
    memory: Memory,
    *,
    lexical_similarity: float,
    profile_relevance: float,
    policy: ProfilePolicy | None,
    now: datetime,
    graph_activation: float = 0.0,
) -> ScoreComponents:
    return ScoreComponents(
        semantic_similarity=None,  # sin embeddings (Sprint 2)
        lexical_similarity=_clamp(lexical_similarity),
        profile_relevance=_clamp(profile_relevance),
        importance=_clamp(memory.importance),
        confidence=_clamp(memory.confidence),
        recency=recency(memory, policy, now),
        graph_activation=_clamp(graph_activation),
        usage_frequency=usage_frequency(memory.access_count),
    )


def combine(components: ScoreComponents, weights: ScoreWeights = DEFAULT_WEIGHTS) -> float:
    """Score en [0, 1]. Sin similitud semantica, su peso se suma al lexical."""
    c = components
    semantic_w, lexical_w = weights.semantic, 0.0
    if c.semantic_similarity is None:
        semantic_w, lexical_w = 0.0, weights.semantic
    score = (
        semantic_w * (c.semantic_similarity or 0.0)
        + lexical_w * (c.lexical_similarity or 0.0)
        + weights.profile_relevance * c.profile_relevance
        + weights.importance * c.importance
        + weights.confidence * c.confidence
        + weights.recency * c.recency
        + weights.graph_activation * c.graph_activation
        + weights.usage_frequency * c.usage_frequency
    )
    return _clamp(score / weights.total())


def explain(
    memory: Memory,
    components: ScoreComponents,
    matched_terms: tuple[str, ...],
    graph_note: str | None = None,
) -> str:
    """Motivo legible en espanol. Solo menciona terminos de la propia consulta, metadatos y, si
    entro o subio por el grafo, `graph_note` (tipo de relacion y peso, nunca contenido)."""
    parts: list[str] = []
    if matched_terms:
        parts.append("coincide con «" + "», «".join(matched_terms) + "» de la consulta")
    if components.profile_relevance > 0:
        parts.append(f"la categoría '{memory.category}' es relevante para lo que se pregunta")
    if graph_note:
        parts.append(graph_note)
    if components.importance >= 0.7:
        parts.append(f"importancia alta ({components.importance:.2f})")
    if components.confidence >= 0.9:
        parts.append(f"confianza alta ({components.confidence:.2f})")
    if components.recency >= 0.9:
        parts.append("dato vigente")
    elif components.recency < 0.5:
        parts.append("dato algo antiguo")
    if not parts:
        parts.append("relevancia general para el perfil")
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."
