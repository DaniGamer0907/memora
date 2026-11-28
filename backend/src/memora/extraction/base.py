"""Contrato común de los extractores (determinista ahora, LLM en el Sprint 3).

Un extractor solo *propone* candidatos: no decide política, no genera IDs ni toca la BD.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from memora.domain.enums import MemoryKind, Sensitivity


class ExtractedCandidate(BaseModel):
    """Propuesta de recuerdo sin decisión de política ni IDs."""

    canonical_key: str | None = None
    content: str
    category: str
    kind: MemoryKind = MemoryKind.SEMANTIC
    subject: str | None = None
    predicate: str | None = None
    value: Any | None = None
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    sensitivity: Sensitivity = Sensitivity.NORMAL


@runtime_checkable
class Extractor(Protocol):
    name: str  # p. ej. "deterministic"
    is_test: bool  # True: debe etiquetarse como test/deterministic, no como IA

    def extract(self, text: str) -> list[ExtractedCandidate]: ...
