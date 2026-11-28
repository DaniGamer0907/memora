"""Extractor LLM: el modelo solo *propone* candidatos (P3).

Pide al proveedor una salida JSON, valida cada candidato con `ExtractedCandidate` y descarta lo
inválido y las categorías desconocidas. La política se aplica después, en código, igual que con
el determinista. Si el proveedor falla, agota el tiempo o devuelve basura, se cae al extractor
determinista y su nombre queda como `deterministic-fallback` (con `is_test = True`), para que la
respuesta de ingest no afirme que lo propuso un LLM.
"""

from __future__ import annotations

import json
import logging
import re

from pydantic import ValidationError

from memora.extraction.base import ExtractedCandidate, Extractor
from memora.providers.base import LLMProvider

logger = logging.getLogger(__name__)

FALLBACK_SUFFIX = "-fallback"

# Categorías que emite el extractor determinista y que existen en los perfiles de ejemplo.
KNOWN_CATEGORIES = frozenset(
    {
        "destination", "travel_budget", "shopping_budget", "travel_dates", "travel_preferences",
        "accessibility_needs", "academic_program", "academic_progress", "subjects",
        "learning_preferences", "study_goals", "size_preferences", "brand_preferences",
        "product_preferences", "allergy", "health",
    }
)  # fmt: skip

SYSTEM_PROMPT = (
    "Extraes hechos personales del usuario a partir de un mensaje en español. "
    'Responde solo con JSON de la forma {"candidates": [...]}. Cada candidato tiene: '
    "canonical_key (p. ej. user.current_city, user.allergy.penicillin), "
    f"category (una de: {', '.join(sorted(KNOWN_CATEGORIES))}), "
    "content (frase corta en español), subject (usuario), predicate, value (texto), "
    "importance y confidence (números de 0 a 1), "
    "sensitivity (normal, sensitive o health_sensitive; salud y alergias son health_sensitive). "
    "No inventes hechos que no estén en el mensaje. Si no hay hechos, responde "
    '{"candidates": []}.'
)


def build_messages(text: str) -> list[dict[str, str]]:
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": text}]


def _json_payload(raw: str) -> object:
    """Quita bloques <think> y vallas de código que algunos modelos añaden alrededor del JSON."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end < start:
        raise ValueError("la salida no contiene un objeto JSON")
    return json.loads(cleaned[start : end + 1])


def _valid_candidate(item: object) -> ExtractedCandidate | None:
    if not isinstance(item, dict):
        return None
    if item.get("category") not in KNOWN_CATEGORIES or not item.get("canonical_key"):
        return None
    if not isinstance(item.get("content"), str) or not item["content"].strip():
        return None
    try:
        return ExtractedCandidate.model_validate(item)
    except ValidationError:
        return None


def parse_candidates(raw: str) -> list[ExtractedCandidate]:
    """Valida la salida del LLM. Lanza ValueError si no tiene la forma esperada."""
    data = _json_payload(raw)
    if not isinstance(data, dict) or not isinstance(data.get("candidates"), list):
        raise ValueError("la salida no tiene la forma {candidates: [...]}")
    items = data["candidates"]
    valid = [cand for cand in map(_valid_candidate, items) if cand is not None]
    if items and not valid:
        raise ValueError("ningún candidato es válido")
    return valid


class LLMExtractor:
    """Implementa el protocolo `Extractor` con un proveedor LLM y un determinista de respaldo."""

    def __init__(self, provider: LLMProvider, fallback: Extractor) -> None:
        self._provider = provider
        self._fallback = fallback
        self.name = provider.name
        self.is_test = False

    def extract(self, text: str) -> list[ExtractedCandidate]:
        if not text.strip():
            return []
        try:
            return parse_candidates(self._provider.chat_json(build_messages(text)))
        except Exception as exc:  # noqa: BLE001 - la ingesta nunca debe fallar por el LLM
            logger.warning(
                "Extractor LLM %s no utilizable (%s); se usa el determinista",
                self._provider.name,
                type(exc).__name__,
            )
            self.name = f"{self._fallback.name}{FALLBACK_SUFFIX}"
            self.is_test = True
            return self._fallback.extract(text)
