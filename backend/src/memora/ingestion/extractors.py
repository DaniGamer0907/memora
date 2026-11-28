"""Factoría de extractores: único punto donde se elige quién propone candidatos."""

from __future__ import annotations

from memora.config import Settings
from memora.extraction.base import Extractor
from memora.extraction.deterministic import DeterministicExtractor


def get_extractor(settings: Settings) -> Extractor:
    """Extractor para la ingesta.

    Hoy devuelve siempre el determinista, aunque `MEMORA_PROVIDER` sea `ollama` u
    `openai_compat`: el extractor LLM llega en el Sprint 3 y se enchufará aquí según
    `settings.memora_provider`, sin tocar el servicio de ingesta ni el router.
    """
    return DeterministicExtractor()
