"""Proveedor determinista por defecto (P3). Modo de pruebas: sin red y sin LLM."""

from __future__ import annotations

from typing import Literal

from memora.providers.base import ProviderError


class DeterministicProvider:
    """Etiquetado como `test`: nunca responde con un LLM real."""

    name = "deterministic"
    kind: Literal["test", "local", "remote"] = "test"

    def list_models(self) -> list[str]:
        return []

    def chat_json(self, messages: list[dict[str, str]]) -> str:
        raise ProviderError("el proveedor determinista de pruebas no tiene LLM")
