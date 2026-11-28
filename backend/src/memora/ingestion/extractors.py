"""Factoría de extractores: único punto donde se elige quién propone candidatos."""

from __future__ import annotations

from memora.config import Settings
from memora.domain.enums import ProviderName
from memora.extraction.base import Extractor
from memora.extraction.deterministic import DeterministicExtractor
from memora.extraction.llm import LLMExtractor
from memora.providers.gateway import ModelGateway


def get_extractor(settings: Settings) -> Extractor:
    """Extractor para la ingesta según `MEMORA_PROVIDER`.

    `ollama` y `openai_compat` usan el LLM (con fallback determinista); el resto, el determinista.
    """
    if settings.memora_provider in (ProviderName.OLLAMA, ProviderName.OPENAI_COMPAT):
        provider = ModelGateway(settings).get_provider(settings.memora_provider)
        return LLMExtractor(provider, fallback=DeterministicExtractor())
    return DeterministicExtractor()
