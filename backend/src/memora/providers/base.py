"""Interfaz de proveedores LLM (P3).

Un proveedor solo sabe hablar con su servidor: listar modelos y pedir una respuesta en JSON.
Nunca decide política ni toca la BD. Los fallos se elevan como `ProviderError` con un mensaje
en español que nunca contiene secretos (API keys).
"""

from __future__ import annotations

from typing import Any, Literal, Protocol, runtime_checkable

# Timeouts en segundos. Un modelo 4B en CPU puede tardar decenas de segundos en el primer token.
CONNECT_TIMEOUT_S = 3.0
TEST_READ_TIMEOUT_S = 10.0
CHAT_READ_TIMEOUT_S = 60.0


class ProviderError(Exception):
    """Fallo al usar un proveedor (conexión, timeout, HTTP, respuesta no válida)."""


@runtime_checkable
class LLMProvider(Protocol):
    name: str
    kind: Literal["test", "local", "remote"]

    def list_models(self) -> list[str]: ...

    def chat_json(self, messages: list[dict[str, str]]) -> str:
        """Devuelve el texto del mensaje del asistente, que debe ser JSON."""
        ...


def describe_http_error(status_code: int) -> str:
    """Mensaje seguro para un HTTP de error; no reenvía el cuerpo de la respuesta."""
    if status_code in (401, 403):
        return f"el servidor rechazó la autenticación (HTTP {status_code})"
    if status_code == 404:
        return "endpoint o modelo no encontrado (HTTP 404)"
    return f"el servidor respondió con HTTP {status_code}"


def as_dict(payload: Any, where: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ProviderError(f"respuesta inesperada de {where}: no es un objeto JSON")
    return payload
