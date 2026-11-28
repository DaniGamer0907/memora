"""Adaptador Ollama via su API nativa (P3).

- `GET {base}/api/tags` lista modelos instalados.
- `POST {base}/api/chat` con `stream=false`, `format="json"` y `think=false` (los modelos qwen3
  razonan por defecto y ese texto rompería el JSON).
"""

from __future__ import annotations

from typing import Any, Literal

import httpx

from memora.providers.base import (
    CHAT_READ_TIMEOUT_S,
    CONNECT_TIMEOUT_S,
    ProviderError,
    as_dict,
    describe_http_error,
)


class OllamaProvider:
    name = "ollama"
    kind: Literal["test", "local", "remote"] = "local"

    def __init__(
        self,
        base_url: str,
        chat_model: str,
        *,
        read_timeout: float = CHAT_READ_TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.chat_model = chat_model
        self._timeout = httpx.Timeout(read_timeout, connect=CONNECT_TIMEOUT_S)
        self._transport = transport

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> Any:
        try:
            with httpx.Client(
                base_url=self.base_url, timeout=self._timeout, transport=self._transport
            ) as client:
                response = client.request(method, path, json=json)
        except httpx.TimeoutException:
            raise ProviderError(f"Ollama no respondió a tiempo en {self.base_url}") from None
        except httpx.HTTPError:
            raise ProviderError(
                f"no se pudo conectar con Ollama en {self.base_url} (¿está ejecutándose?)"
            ) from None
        if response.status_code >= 400:
            raise ProviderError(f"Ollama: {describe_http_error(response.status_code)}")
        try:
            return response.json()
        except ValueError:
            raise ProviderError("Ollama devolvió una respuesta que no es JSON") from None

    def list_models(self) -> list[str]:
        payload = as_dict(self._request("GET", "/api/tags"), "Ollama")
        models = payload.get("models", [])
        return [m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str)]

    def chat_json(self, messages: list[dict[str, str]]) -> str:
        body = {
            "model": self.chat_model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "think": False,
            "options": {"temperature": 0},
        }
        payload = as_dict(self._request("POST", "/api/chat", body), "Ollama")
        message = payload.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderError("Ollama no devolvió texto en message.content")
        return content
