"""ModelGateway (P3): único punto que conoce los adaptadores y su configuración.

Solo expone configuración no secreta y pruebas de conexión. La API key se lee de `Settings`
y se entrega únicamente al adaptador; nunca sale de este módulo en una respuesta ni en un log.
"""

from __future__ import annotations

import logging
import time
import httpx

from memora.config import Settings
from memora.domain.enums import ProviderName
from memora.domain.models import ProviderInfo, ProvidersResponse, ProviderTestResponse
from memora.providers.base import (
    CHAT_READ_TIMEOUT_S,
    TEST_READ_TIMEOUT_S,
    LLMProvider,
    ProviderError,
)
from memora.providers.deterministic import DeterministicProvider
from memora.providers.ollama import OllamaProvider
from memora.providers.openai_compat import OpenAICompatProvider

logger = logging.getLogger(__name__)

PROVIDER_NAMES = (ProviderName.DETERMINISTIC, ProviderName.OLLAMA, ProviderName.OPENAI_COMPAT)


class ModelGateway:
    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None) -> None:
        self._settings = settings
        self._transport = transport  # solo para tests (httpx.MockTransport)

    @property
    def active(self) -> str:
        return self._settings.memora_provider

    def get_provider(self, name: str, *, read_timeout: float = CHAT_READ_TIMEOUT_S) -> LLMProvider:
        """Adaptador para `name`. Lanza ProviderError si el nombre no existe."""
        s = self._settings
        if name == ProviderName.DETERMINISTIC:
            return DeterministicProvider()
        if name == ProviderName.OLLAMA:
            return OllamaProvider(
                s.ollama_base_url,
                s.ollama_chat_model,
                read_timeout=read_timeout,
                transport=self._transport,
            )
        if name == ProviderName.OPENAI_COMPAT:
            return OpenAICompatProvider(
                s.openai_compatible_base_url,
                s.openai_compatible_api_key.get_secret_value(),
                s.openai_compatible_model,
                read_timeout=read_timeout,
                transport=self._transport,
            )
        raise ProviderError(f"proveedor desconocido: {name!r}")

    def list_info(self) -> ProvidersResponse:
        s = self._settings
        infos = [
            ProviderInfo(
                name=ProviderName.DETERMINISTIC,
                kind="test",
                active=self.active == ProviderName.DETERMINISTIC,
                configured=True,
            ),
            ProviderInfo(
                name=ProviderName.OLLAMA,
                kind="local",
                active=self.active == ProviderName.OLLAMA,
                configured=bool(s.ollama_base_url and s.ollama_chat_model),
                base_url=s.ollama_base_url,
                chat_model=s.ollama_chat_model,
                embedding_model=s.ollama_embedding_model,
            ),
            ProviderInfo(
                name=ProviderName.OPENAI_COMPAT,
                kind="remote",
                active=self.active == ProviderName.OPENAI_COMPAT,
                configured=bool(
                    s.openai_compatible_base_url
                    and s.openai_compatible_model
                    and s.has_openai_compatible_key
                ),
                base_url=s.openai_compatible_base_url or None,
                chat_model=s.openai_compatible_model or None,
                has_api_key=s.has_openai_compatible_key,
            ),
        ]
        return ProvidersResponse(active=self.active, providers=infos)

    def test_connection(self, name: str | None = None) -> ProviderTestResponse:
        """Comprueba conexión, latencia y modelos. Nunca lanza: todo fallo es `ok=False`."""
        name = name or self.active
        if name == ProviderName.DETERMINISTIC:
            return ProviderTestResponse(
                provider=name, ok=True, detail="Proveedor determinista de pruebas: sin red ni LLM."
            )
        if name == ProviderName.OLLAMA:
            return self._test_ollama()
        if name == ProviderName.OPENAI_COMPAT:
            return self._test_openai_compat()
        return ProviderTestResponse(
            provider=name, ok=False, detail=f"Proveedor desconocido: {name!r}."
        )

    def _test_ollama(self) -> ProviderTestResponse:
        s = self._settings
        if not s.ollama_base_url or not s.ollama_chat_model:
            return ProviderTestResponse(
                provider=ProviderName.OLLAMA,
                ok=False,
                detail="Ollama no configurado: falta OLLAMA_BASE_URL u OLLAMA_CHAT_MODEL.",
            )
        return self._probe(
            ProviderName.OLLAMA, s.ollama_chat_model, "Ollama", s.ollama_base_url
        )

    def _test_openai_compat(self) -> ProviderTestResponse:
        s = self._settings
        if not s.openai_compatible_base_url:
            return ProviderTestResponse(
                provider=ProviderName.OPENAI_COMPAT,
                ok=False,
                detail="Endpoint compatible no configurado: falta OPENAI_COMPATIBLE_BASE_URL.",
            )
        if not s.has_openai_compatible_key:
            return ProviderTestResponse(
                provider=ProviderName.OPENAI_COMPAT,
                ok=False,
                detail="Falta OPENAI_COMPATIBLE_API_KEY: sin clave no se llama al endpoint remoto.",
            )
        return self._probe(
            ProviderName.OPENAI_COMPAT,
            s.openai_compatible_model,
            "El endpoint compatible",
            s.openai_compatible_base_url,
        )

    def _probe(self, name: str, chat_model: str, label: str, url: str) -> ProviderTestResponse:
        provider = self.get_provider(name, read_timeout=TEST_READ_TIMEOUT_S)
        started = time.perf_counter()
        try:
            models = provider.list_models()
        except ProviderError as exc:
            return ProviderTestResponse(provider=name, ok=False, detail=f"{label}: {exc}.")
        latency = round((time.perf_counter() - started) * 1000, 1)
        if not chat_model:
            return ProviderTestResponse(
                provider=name,
                ok=False,
                latency_ms=latency,
                detail=f"{label} responde, pero no hay modelo configurado.",
                available_models=models,
            )
        installed = chat_model in models or f"{chat_model}:latest" in models
        if not installed:
            return ProviderTestResponse(
                provider=name,
                ok=False,
                latency_ms=latency,
                detail=f"{label} responde, pero el modelo {chat_model!r} no está disponible.",
                available_models=models,
            )
        return ProviderTestResponse(
            provider=name,
            ok=True,
            latency_ms=latency,
            detail=f"{label} responde en {url} y el modelo {chat_model!r} está disponible.",
            available_models=models,
        )

