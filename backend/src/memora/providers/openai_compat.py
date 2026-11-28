"""Adaptador OpenAI-compatible via httpx (P3).

- `GET {base}/models` y `POST {base}/chat/completions` con `Authorization: Bearer <key>`.
- `base` admite con o sin sufijo `/v1` (`https://api.openai.com/v1` o `http://localhost:1234`).
- La clave viaja solo en la cabecera; no aparece en URLs, mensajes de error ni logs.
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


class OpenAICompatProvider:
    name = "openai_compat"
    kind: Literal["test", "local", "remote"] = "remote"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        chat_model: str,
        *,
        read_timeout: float = CHAT_READ_TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        root = base_url.rstrip("/")
        self.base_url = root if root.endswith("/v1") else f"{root}/v1"
        self.chat_model = chat_model
        self._api_key = api_key
        self._timeout = httpx.Timeout(read_timeout, connect=CONNECT_TIMEOUT_S)
        self._transport = transport

    def _request(self, method: str, path: str, json: dict[str, Any] | None = None) -> Any:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            with httpx.Client(
                base_url=self.base_url,
                headers=headers,
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = client.request(method, path, json=json)
        except httpx.TimeoutException:
            raise ProviderError(
                f"el endpoint compatible no respondió a tiempo ({self.base_url})"
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                f"no se pudo conectar con el endpoint compatible ({self.base_url})"
            ) from None
        if response.status_code >= 400:
            raise ProviderError(f"endpoint compatible: {describe_http_error(response.status_code)}")
        try:
            return response.json()
        except ValueError:
            raise ProviderError(
                "el endpoint compatible devolvió una respuesta que no es JSON"
            ) from None

    def list_models(self) -> list[str]:
        payload = as_dict(self._request("GET", "/models"), "el endpoint compatible")
        data = payload.get("data", [])
        return [m["id"] for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)]

    def chat_json(self, messages: list[dict[str, str]]) -> str:
        body = {
            "model": self.chat_model,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        payload = as_dict(
            self._request("POST", "/chat/completions", body), "el endpoint compatible"
        )
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("el endpoint compatible no devolvió choices[0].message") from None
        if not isinstance(content, str):
            raise ProviderError("el endpoint compatible devolvió un contenido que no es texto")
        return content
