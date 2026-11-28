"""Modelos Pydantic de request/response de todos los endpoints de docs/06.

Es el contrato publicado en `/openapi.json`; el frontend genera sus tipos a
partir de él. Los timestamps son cadenas ISO-8601 en UTC.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from memora.domain.enums import (
    BenchmarkStrategy,
    ConsentStatus,
    MemoryKind,
    MemoryScope,
    MemoryStatus,
    PolicyDecision,
    RetrievalMode,
    Sensitivity,
)

Score = float  # normalizado a [0, 1]

# Límites de entrada (la API es local, pero un cliente local o una página con rebinding no debe
# poder fabricar peticiones de megabytes ni valores que rompan el motor).
MAX_TEXT = 8000
CATEGORY_PATTERN = r"^[a-z][a-z0-9_]{0,39}$"
Category = Annotated[str, StringConstraints(pattern=CATEGORY_PATTERN)]
CategoryList = Annotated[list[Category], Field(max_length=64)]
ProfileId = Annotated[str, StringConstraints(min_length=1, max_length=80)]
Source = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,40}$")]
RetentionDays = Annotated[int, Field(ge=1, le=3650)]
MAX_OFFSET = 1_000_000


def check_json_value(value: Any) -> None:
    """Valor JSON libre (`value`, tipo Any, que pydantic no valida por dentro): sin NaN ni Infinity
    (no existen en JSON estándar) y con texto válido. Un surrogate suelto no se puede guardar en
    SQLite; los campos tipados `str` ya los rechaza pydantic."""
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("value no admite NaN ni Infinity")
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("texto con caracteres no válidos") from None
    elif isinstance(value, dict):
        for key, item in value.items():
            check_json_value(key)
            check_json_value(item)
    elif isinstance(value, list):
        for item in value:
            check_json_value(item)


def parse_utc_timestamp(text: str) -> datetime:
    """Fecha ISO-8601 con zona UTC explícita (`Z` o `+00:00`). ValueError en cualquier otro caso."""
    message = "expires_at debe ser una fecha ISO-8601 en UTC (p. ej. 2030-01-31T12:00:00Z)"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(message) from None
    if parsed.utcoffset() != timedelta(0):
        raise ValueError(message)
    return parsed.replace(tzinfo=timezone.utc)


def format_utc_timestamp(moment: datetime) -> str:
    """Formato de almacenamiento: ISO-8601 UTC con milisegundos y sufijo Z (comparable como texto)."""
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class ErrorResponse(BaseModel):
    detail: str


# ---------------------------------------------------------------- health


class DatabaseHealth(BaseModel):
    ok: bool
    path: str
    fts5: bool = Field(description="Índice léxico FTS5 disponible y creado")
    schema_version: int | None = None
    profiles_count: int | None = None
    error: str | None = None


class ProviderHealth(BaseModel):
    configured: str = Field(description="Valor de MEMORA_PROVIDER")
    is_test_provider: bool = Field(description="True si es el proveedor determinista de pruebas")
    chat_model: str | None = None
    embedding_model: str | None = None
    base_url: str | None = None
    has_api_key: bool = Field(description="Nunca se devuelve la clave, solo si existe")
    reachable: bool | None = Field(
        default=None, description="null: no comprobado aquí; usar POST /providers/test"
    )


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "memora-backend"
    version: str
    time: str
    database: DatabaseHealth
    provider: ProviderHealth


# ---------------------------------------------------------------- profiles


class ProfilePolicy(BaseModel):
    """Política ejecutable de un perfil (docs/05). Default deny."""

    allow_categories: CategoryList = Field(default_factory=list)
    deny_categories: CategoryList = Field(default_factory=list)
    sensitive_categories_require_consent: CategoryList = Field(default_factory=list)
    retention_days: dict[Category, RetentionDays | None] = Field(
        default_factory=dict,
        max_length=64,
        description="TTL en días (1-3650) por categoría; null = sin expiración",
    )
    max_retrieval: int = Field(default=5, ge=1, le=50)
    allow_shared_scope: bool = False
    require_confirmation_for_sensitive: bool = True
    synthetic_data_only: bool = False


class AgentProfile(BaseModel):
    id: str
    name: str
    description: str | None = None
    policy: ProfilePolicy
    created_at: str
    updated_at: str


class ProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    policy: ProfilePolicy


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    policy: ProfilePolicy | None = None


# ---------------------------------------------------------------- memories


class Memory(BaseModel):
    id: str
    profile_id: str
    scope: MemoryScope
    kind: MemoryKind
    category: str
    canonical_key: str | None = None
    subject: str | None = None
    predicate: str | None = None
    value: Any | None = None
    content: str
    importance: Score = Field(ge=0, le=1)
    confidence: Score = Field(ge=0, le=1)
    sensitivity: Sensitivity
    consent_status: ConsentStatus
    source: str
    status: MemoryStatus
    created_at: str
    updated_at: str
    last_accessed_at: str | None = None
    expires_at: str | None = None
    access_count: int = 0


class MemoryListResponse(BaseModel):
    items: list[Memory]
    total: int


class MemoryUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    value: Any | None = None
    category: Category | None = None
    scope: MemoryScope | None = None
    importance: Score | None = Field(default=None, ge=0, le=1)
    confidence: Score | None = Field(default=None, ge=0, le=1)
    expires_at: str | None = Field(
        default=None,
        max_length=40,
        description="ISO-8601 UTC. Solo puede acortar la vigencia: no supera el TTL del perfil "
        "contado desde ahora ni reabre un recuerdo ya expirado.",
    )
    change_reason: str | None = Field(default=None, max_length=500)

    @field_validator("value")
    @classmethod
    def _value_not_huge(cls, v: Any) -> Any:
        check_json_value(v)
        if len(json.dumps(v, default=str)) > 2000:
            raise ValueError("value demasiado grande (máx. 2000 caracteres serializado)")
        return v

    @field_validator("expires_at")
    @classmethod
    def _expires_utc(cls, v: str | None) -> str | None:
        return None if v is None else format_utc_timestamp(parse_utc_timestamp(v))


class IngestRequest(BaseModel):
    profile_id: ProfileId
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    source: Source = "user_message"
    require_approval: bool = False


class MemoryCandidate(BaseModel):
    """Recuerdo propuesto por el extractor y ya evaluado por la política."""

    canonical_key: str | None = Field(
        default=None, description="null si la decisión es deny (no se devuelve lo denegado)"
    )
    content: str | None = Field(
        default=None,
        description="Texto propuesto. null si la decisión es deny: de lo denegado solo se "
        "devuelve categoría, decisión y motivo",
    )
    category: str
    kind: MemoryKind = MemoryKind.SEMANTIC
    subject: str | None = None
    predicate: str | None = None
    value: Any | None = None
    importance: Score = Field(ge=0, le=1)
    confidence: Score = Field(ge=0, le=1)
    sensitivity: Sensitivity = Sensitivity.NORMAL
    policy_decision: PolicyDecision
    reason: str
    memory_id: str | None = Field(
        default=None, description="ID del recuerdo guardado o pendiente, si se creó"
    )


class IngestResponse(BaseModel):
    candidates: list[MemoryCandidate]
    stored_ids: list[str] = Field(default_factory=list)
    requires_confirmation: list[str] = Field(
        default_factory=list,
        description="IDs de recuerdos pendientes; aprobar con POST /memories/{id}/approve",
    )
    extractor: str | None = Field(default=None, description="Nombre del extractor usado")
    is_test_extractor: bool | None = Field(
        default=None, description="True si es el extractor determinista de pruebas (no es IA)"
    )


class ApproveRequest(BaseModel):
    grant_consent: bool = Field(
        default=False, description="Consentimiento explícito para un dato sensible"
    )


class ArchiveRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class DeleteResponse(BaseModel):
    id: str
    deleted: bool = True


class RetrieveRequest(BaseModel):
    profile_id: ProfileId
    query: str = Field(min_length=1, max_length=MAX_TEXT)
    top_k: int | None = Field(
        default=None, ge=1, le=50, description="Por defecto, max_retrieval del perfil"
    )

class ScoreComponents(BaseModel):
    semantic_similarity: Score | None = None
    lexical_similarity: Score | None = None
    profile_relevance: Score = 0.0
    importance: Score = 0.0
    confidence: Score = 0.0
    recency: Score = 0.0
    graph_activation: Score = 0.0
    usage_frequency: Score = 0.0


class RetrievedMemory(BaseModel):
    memory: Memory
    score: Score
    score_components: ScoreComponents
    reason: str


class ExclusionSummary(BaseModel):
    """Por qué se excluyeron recuerdos, sin revelar su contenido."""

    reason: str
    count: int


class RetrieveResponse(BaseModel):
    memories: list[RetrievedMemory]
    retrieval_mode: RetrievalMode
    blocked_count: int = 0
    exclusions: list[ExclusionSummary] = Field(default_factory=list)
    context_text: str | None = None


class MemoryVersion(BaseModel):
    id: str
    memory_id: str
    previous_value: Any | None = None
    new_value: Any | None = None
    change_reason: str | None = None
    source: str | None = None
    created_at: str


class MemoryVersionsResponse(BaseModel):
    memory_id: str
    versions: list[MemoryVersion]


# ---------------------------------------------------------------- graph


class GraphNode(BaseModel):
    id: str
    label: str
    profile_id: str
    scope: MemoryScope
    kind: MemoryKind
    category: str
    importance: Score
    status: MemoryStatus
    access_count: int = 0


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation_type: str
    weight: Score
    created_at: str
    last_reinforced_at: str | None = None


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


# ---------------------------------------------------------------- events


class MemoryEvent(BaseModel):
    id: str
    profile_id: str | None = None
    event_type: str
    memory_ids: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class EventListResponse(BaseModel):
    items: list[MemoryEvent]
    total: int


# ---------------------------------------------------------------- providers


class ProviderInfo(BaseModel):
    """Configuración no secreta de un proveedor."""

    name: str
    kind: Literal["test", "local", "remote"]
    active: bool
    configured: bool
    base_url: str | None = None
    chat_model: str | None = None
    embedding_model: str | None = None
    has_api_key: bool = False


class ProvidersResponse(BaseModel):
    active: str
    providers: list[ProviderInfo]


class ProviderTestRequest(BaseModel):
    provider: str | None = Field(default=None, description="Por defecto, el proveedor activo")


class ProviderTestResponse(BaseModel):
    provider: str
    ok: bool
    latency_ms: float | None = None
    detail: str
    available_models: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- benchmarks


class BenchmarkRunRequest(BaseModel):
    strategies: list[BenchmarkStrategy] = Field(
        default_factory=lambda: list(BenchmarkStrategy), min_length=1
    )
    top_k: int = Field(default=5, ge=1, le=50)


class BenchmarkStrategyResult(BaseModel):
    strategy: BenchmarkStrategy
    description: str
    precision_at_k: float
    recall_at_k: float
    irrelevant_rate: float
    update_accuracy: float
    persistence: float
    latency_ms_avg: float
    queries: int


class BenchmarkRunResponse(BaseModel):
    run_id: str
    created_at: str
    dataset_name: str
    dataset_size: int
    provider: str
    hardware: dict[str, Any] = Field(default_factory=dict)
    top_k: int
    results: list[BenchmarkStrategyResult]
    output_files: list[str] = Field(default_factory=list)
