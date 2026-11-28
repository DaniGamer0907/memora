"""Proveedores (P3): gateway, Ollama y OpenAI-compatible con httpx.MockTransport (sin red real).

Los fallos de conexión se simulan en el transporte; el endpoint se prueba contra un puerto
loopback cerrado (127.0.0.1:9), que responde «conexión rechazada» al instante.
"""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from memora.config import Settings
from memora.domain.enums import ProviderName
from memora.providers.gateway import ModelGateway

SECRET = "sk-test-NO-DEBE-APARECER-123"


def _settings(**overrides) -> Settings:
    base = {"_env_file": None, "memora_database_path": "unused.sqlite3"}
    return Settings(**(base | overrides))


def _gateway(handler, **overrides) -> ModelGateway:
    return ModelGateway(_settings(**overrides), transport=httpx.MockTransport(handler))


def _no_network(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"no debía llamarse al proveedor: {request.url}")


def test_lista_de_proveedores_sin_secretos() -> None:
    gw = _gateway(_no_network, memora_provider="openai_compat", openai_compatible_base_url="https://x.test/v1",
                  openai_compatible_model="m", openai_compatible_api_key=SECRET)
    info = gw.list_info()
    assert info.active == "openai_compat"
    names = {p.name: p for p in info.providers}
    assert set(names) == {"deterministic", "ollama", "openai_compat"}
    assert names["openai_compat"].active is True and names["openai_compat"].has_api_key is True
    assert names["ollama"].base_url == "http://localhost:11434"
    assert SECRET not in info.model_dump_json()


def test_determinista_ok_sin_red() -> None:
    result = _gateway(_no_network).test_connection("deterministic")
    assert result.ok is True and result.latency_ms is None
    assert "sin red" in result.detail


def test_ollama_ok_lista_modelos_y_latencia() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b", "model": "qwen3:4b"}]})

    result = _gateway(handler).test_connection("ollama")
    assert result.ok is True
    assert result.available_models == ["qwen3:4b"]
    assert result.latency_ms is not None and result.latency_ms >= 0


def test_ollama_modelo_no_instalado_da_ok_false() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "llama3:8b"}]})

    result = _gateway(handler).test_connection("ollama")
    assert result.ok is False
    assert "qwen3:4b" in result.detail
    assert result.available_models == ["llama3:8b"]


def test_ollama_apagado_da_ok_false_con_detalle() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    result = _gateway(handler).test_connection("ollama")
    assert result.ok is False
    assert "no se pudo conectar" in result.detail


def test_ollama_timeout_da_ok_false() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("tarda demasiado", request=request)

    result = _gateway(handler).test_connection("ollama")
    assert result.ok is False and "a tiempo" in result.detail


def test_openai_sin_key_no_llama_al_endpoint() -> None:
    gw = _gateway(_no_network, openai_compatible_base_url="https://x.test/v1", openai_compatible_model="m")
    result = gw.test_connection("openai_compat")
    assert result.ok is False
    assert "API_KEY" in result.detail


def test_openai_sin_url_da_ok_false() -> None:
    result = _gateway(_no_network).test_connection("openai_compat")
    assert result.ok is False and "BASE_URL" in result.detail


def test_openai_ok_envia_bearer_y_no_filtra_la_clave() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization", "")
        return httpx.Response(200, json={"data": [{"id": "gpt-x"}]})

    gw = _gateway(handler, openai_compatible_base_url="https://x.test", openai_compatible_model="gpt-x",
                  openai_compatible_api_key=SECRET)
    result = gw.test_connection("openai_compat")
    assert result.ok is True and result.available_models == ["gpt-x"]
    assert seen["url"] == "https://x.test/v1/models"  # añade /v1 si falta
    assert seen["auth"] == f"Bearer {SECRET}"
    assert SECRET not in result.model_dump_json()


def test_openai_401_no_refleja_el_cuerpo_ni_la_clave() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": f"invalid key {SECRET}"})

    gw = _gateway(handler, openai_compatible_base_url="https://x.test/v1", openai_compatible_model="m",
                  openai_compatible_api_key=SECRET)
    result = gw.test_connection("openai_compat")
    assert result.ok is False and "401" in result.detail
    assert SECRET not in result.model_dump_json()


def test_proveedor_desconocido_no_lanza() -> None:
    result = _gateway(_no_network).test_connection("nope")
    assert result.ok is False


def test_endpoint_get_providers_y_post_test_sin_ollama(db_path) -> None:
    from memora.main import create_app

    settings = _settings(
        memora_database_path=str(db_path),
        memora_provider="openai_compat",
        openai_compatible_base_url="https://x.test/v1",
        openai_compatible_model="m",
        openai_compatible_api_key=SECRET,
        ollama_base_url="http://127.0.0.1:9",
    )
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
        listing = client.get("/providers")
        assert listing.status_code == 200
        assert SECRET not in listing.text
        assert listing.json()["active"] == "openai_compat"

        off = client.post("/providers/test", json={"provider": "ollama"})
        assert off.status_code == 200
        body = off.json()
        assert body["ok"] is False and body["provider"] == "ollama"
        assert "no se pudo conectar" in body["detail"]

        default = client.post("/providers/test")  # sin cuerpo: proveedor activo, sin key real de red
        assert default.status_code == 200
        assert SECRET not in default.text
