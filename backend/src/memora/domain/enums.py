"""Enums del dominio. Los valores son los que se guardan en SQLite y viajan por la API."""

from __future__ import annotations

from enum import StrEnum


class MemoryStatus(StrEnum):
    PENDING = "pending"  # candidato a la espera de aprobación/consentimiento
    ACTIVE = "active"
    ARCHIVED = "archived"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"
    DELETED = "deleted"


class MemoryScope(StrEnum):
    PROFILE = "profile"
    SHARED = "shared"


class MemoryKind(StrEnum):
    SEMANTIC = "semantic"
    EPISODIC = "episodic"
    PROCEDURAL = "procedural"


class Sensitivity(StrEnum):
    NORMAL = "normal"
    SENSITIVE = "sensitive"
    HEALTH_SENSITIVE = "health_sensitive"


class ConsentStatus(StrEnum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    GRANTED = "granted"
    DENIED = "denied"
    REVOKED = "revoked"


class PolicyDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_CONSENT = "require_consent"  # dato sensible: exige consentimiento explícito
    REQUIRE_APPROVAL = "require_approval"  # el perfil o la petición piden confirmación


class RetrievalMode(StrEnum):
    HYBRID = "hybrid"
    SEMANTIC = "semantic"
    LEXICAL = "lexical"


class ProviderName(StrEnum):
    DETERMINISTIC = "deterministic"  # modo de pruebas, sin LLM
    OLLAMA = "ollama"
    OPENAI_COMPAT = "openai_compat"


class BenchmarkStrategy(StrEnum):
    A = "A"
    B = "B"
    C = "C"
