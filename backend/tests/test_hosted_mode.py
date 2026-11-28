"""Modo alojado (Render): MEMORA_DEPLOY_MODE=hosted. El modo local no debe cambiar."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from memora.config import LOCAL_TRUSTED_HOSTS, Settings
from memora.main import create_app

API_HOST = "memora-api.onrender.com"
FRONT_ORIGIN = "https://memora-desktop.onrender.com"


def _hosted(db_path: Path, **over) -> Settings:
    args = dict(
        _env_file=None,
        memora_database_path=str(db_path),
        memora_provider="deterministic",
        memora_deploy_mode="hosted",
        memora_host="0.0.0.0",
        PORT="10000",
        RENDER_EXTERNAL_HOSTNAME=API_HOST,
        MEMORA_CORS_ORIGINS=FRONT_ORIGIN,
    )
    args.update(over)
    return Settings(**args)


# ---------------------------------------------------------------- local sin cambios


def test_local_defaults_keep_loopback_hosts_and_port(db_path: Path):
    settings = Settings(_env_file=None, memora_database_path=str(db_path))
    assert settings.memora_deploy_mode == "local"
    assert settings.trusted_hosts == LOCAL_TRUSTED_HOSTS
    assert settings.extra_cors_origins == []
    assert settings.serving_port == 8765


def test_local_ignores_render_variables(db_path: Path):
    # PORT y RENDER_EXTERNAL_HOSTNAME no deben alterar un arranque local.
    settings = Settings(
        _env_file=None,
        memora_database_path=str(db_path),
        PORT="10000",
        RENDER_EXTERNAL_HOSTNAME=API_HOST,
        MEMORA_CORS_ORIGINS=FRONT_ORIGIN,
    )
    assert settings.serving_port == 8765
    assert API_HOST not in settings.trusted_hosts
    assert settings.extra_cors_origins == []


def test_local_still_refuses_non_loopback_bind():
    with pytest.raises(ValidationError, match="loopback"):
        Settings(_env_file=None, memora_host="0.0.0.0")


def test_local_app_rejects_render_host(settings: Settings):
    with TestClient(create_app(settings), base_url=f"http://{API_HOST}") as client:
        assert client.get("/health").status_code == 400


# ---------------------------------------------------------------- configuración hosted


def test_hosted_uses_render_port_and_bind(db_path: Path):
    settings = _hosted(db_path)
    assert settings.serving_port == 10000
    assert settings.memora_host == "0.0.0.0"
    assert settings.trusted_hosts == [API_HOST]
    assert settings.extra_cors_origins == [FRONT_ORIGIN]


def test_hosted_adds_allowed_hosts_list(db_path: Path):
    settings = _hosted(db_path, MEMORA_ALLOWED_HOSTS="api.ejemplo.dev, otro.ejemplo.dev")
    assert settings.trusted_hosts == [API_HOST, "api.ejemplo.dev", "otro.ejemplo.dev"]


def test_hosted_without_port_falls_back_to_memora_port(db_path: Path):
    assert _hosted(db_path, PORT=None).serving_port == 8765


@pytest.mark.parametrize("host", ["192.168.1.5", ""])
def test_hosted_rejects_other_bind_hosts(db_path: Path, host: str):
    with pytest.raises(ValidationError, match="modo hosted"):
        _hosted(db_path, memora_host=host)


@pytest.mark.parametrize(
    "origin",
    ["*", "http://memora-desktop.onrender.com", "https://memora-desktop.onrender.com/", "https://"],
)
def test_hosted_rejects_unsafe_cors_origins(db_path: Path, origin: str):
    with pytest.raises(ValidationError, match="Origen"):
        _hosted(db_path, MEMORA_CORS_ORIGINS=origin)


def test_hosted_rejects_host_with_scheme(db_path: Path):
    with pytest.raises(ValidationError, match="Host"):
        _hosted(db_path, MEMORA_ALLOWED_HOSTS="https://api.ejemplo.dev")


# ---------------------------------------------------------------- peticiones hosted


@pytest.fixture
def hosted_client(db_path: Path) -> TestClient:
    with TestClient(create_app(_hosted(db_path)), base_url=f"https://{API_HOST}") as client:
        yield client


def test_hosted_accepts_configured_host(hosted_client: TestClient):
    assert hosted_client.get("/health").status_code == 200


def test_hosted_rejects_foreign_and_local_hosts(hosted_client: TestClient):
    assert hosted_client.get("/health", headers={"Host": "evil.example"}).status_code == 400
    assert hosted_client.get("/health", headers={"Host": "localhost:10000"}).status_code == 400


def test_hosted_allows_configured_origin_only(hosted_client: TestClient):
    preflight = {"Access-Control-Request-Method": "POST"}
    ok = hosted_client.options("/memories/ingest", headers={"Origin": FRONT_ORIGIN, **preflight})
    assert ok.headers.get("access-control-allow-origin") == FRONT_ORIGIN

    foreign = hosted_client.options(
        "/memories/ingest", headers={"Origin": "https://otro.example", **preflight}
    )
    assert "access-control-allow-origin" not in foreign.headers

    local = hosted_client.options(
        "/memories/ingest", headers={"Origin": "http://localhost:5173", **preflight}
    )
    assert local.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_hosted_keeps_body_limit(hosted_client: TestClient):
    big = b'{"profile_id": "travel_agent", "text": "' + b"x" * (300 * 1024) + b'"}'
    resp = hosted_client.post(
        "/memories/ingest", content=big, headers={"content-type": "application/json"}
    )
    assert resp.status_code == 413
