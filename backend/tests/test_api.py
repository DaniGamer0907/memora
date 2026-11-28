from __future__ import annotations

import json

from fastapi.testclient import TestClient

from memora.config import REPO_ROOT, Settings
from memora.main import create_app

SEED_PROFILES = json.loads(
    (REPO_ROOT / "examples" / "agent_profiles.json").read_text(encoding="utf-8")
)

# Contrato de docs/06: (método, ruta)
EXPECTED_ROUTES = {
    ("get", "/health"),
    ("get", "/profiles"),
    ("post", "/profiles"),
    ("patch", "/profiles/{profile_id}"),
    ("get", "/memories"),
    ("post", "/memories/ingest"),
    ("post", "/memories/{memory_id}/approve"),
    ("post", "/memories/retrieve"),
    ("patch", "/memories/{memory_id}"),
    ("post", "/memories/{memory_id}/archive"),
    ("delete", "/memories/{memory_id}"),
    ("get", "/memories/{memory_id}/versions"),
    ("get", "/graph"),
    ("get", "/events"),
    ("get", "/providers"),
    ("post", "/providers/test"),
    ("post", "/benchmarks/run"),
}


def test_health_reports_database_fts_and_provider(client: TestClient, settings: Settings) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"]["ok"] is True
    assert body["database"]["fts5"] is True
    assert body["database"]["path"] == str(settings.database_path)
    assert body["database"]["profiles_count"] == len(SEED_PROFILES)
    assert body["provider"]["configured"] == "deterministic"
    assert body["provider"]["is_test_provider"] is True
    assert body["time"].endswith("Z")


def test_health_never_exposes_api_key(db_path) -> None:
    secret = "sk-test-do-not-leak"
    settings = Settings(
        _env_file=None,
        memora_database_path=str(db_path),
        memora_provider="openai_compat",
        openai_compatible_api_key=secret,
        openai_compatible_base_url="https://example.invalid/v1",
    )
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
        response = client.get("/health")
    assert response.json()["provider"]["has_api_key"] is True
    assert secret not in response.text


def test_profiles_returns_seeded_profiles(client: TestClient) -> None:
    response = client.get("/profiles")
    assert response.status_code == 200
    profiles = {profile["id"]: profile for profile in response.json()}
    assert set(profiles) == {entry["id"] for entry in SEED_PROFILES}

    travel = profiles["travel_agent"]
    assert travel["name"] == "Travel Agent"
    assert "travel_budget" in travel["policy"]["allow_categories"]
    assert "allergy" in travel["policy"]["sensitive_categories_require_consent"]
    assert travel["policy"]["retention_days"]["travel_preferences"] is None
    assert profiles["health_context_demo"]["policy"]["synthetic_data_only"] is True


def test_seed_is_idempotent_across_restarts(settings: Settings) -> None:
    for _ in range(2):
        with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
            profiles = client.get("/profiles").json()
        assert len(profiles) == len(SEED_PROFILES)
    assert profiles[0]["created_at"] == profiles[0]["updated_at"]


def test_openapi_publishes_full_contract(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    published = {(method, path) for path, methods in paths.items() for method in methods}
    assert published == EXPECTED_ROUTES


def test_pending_endpoints_answer_501(client: TestClient) -> None:
    # /memories/ingest, /approve, /retrieve, GET /memories y GET /graph ya están implementados.
    retrieve = client.post("/memories/retrieve", json={"profile_id": "travel_agent", "query": "x"})
    assert retrieve.status_code == 200
    assert client.get("/graph").status_code == 200
    assert client.post("/benchmarks/run").status_code == 501
    # El contrato ya valida la entrada aunque falte la lógica.
    assert client.post("/memories/ingest", json={"profile_id": "travel_agent"}).status_code == 422


def test_cors_only_allows_local_origins(client: TestClient) -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in blocked.headers
