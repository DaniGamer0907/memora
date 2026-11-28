"""Escenarios de la demo sobre los 4 perfiles del seed (docs/07)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from memora.config import Settings
from memora.main import create_app
from memora.repositories import versions as versions_repo

MESSAGE = (
    "Me mudé a Medellín, mi presupuesto de viaje es 2.000.000 COP, "
    "estudio Ingeniería de Sistemas y tengo alergia a la penicilina"
)


def _ingest(client: TestClient, profile_id: str, text: str = MESSAGE) -> dict:
    resp = client.post("/memories/ingest", json={"profile_id": profile_id, "text": text})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _memories(client: TestClient, profile_id: str, status: str | None = None) -> list[dict]:
    params = {"profile_id": profile_id, **({"status": status} if status else {})}
    return client.get("/memories", params=params).json()["items"]


def _categories(client: TestClient, profile_id: str, status: str = "active") -> set[str]:
    return {m["category"] for m in _memories(client, profile_id, status)}


def test_travel_agent_keeps_city_and_budget_only(client: TestClient):
    _ingest(client, "travel_agent")
    assert _categories(client, "travel_agent") == {"destination", "travel_budget"}
    assert _memories(client, "travel_agent", "pending") == []


def test_tutor_agent_keeps_program_only(client: TestClient):
    _ingest(client, "tutor_agent")
    assert _categories(client, "tutor_agent") == {"academic_program"}
    assert _memories(client, "tutor_agent", "pending") == []


def test_shopping_agent_stores_nothing(client: TestClient):
    body = _ingest(client, "shopping_agent")
    assert body["stored_ids"] == [] and body["requires_confirmation"] == []
    assert client.get("/memories", params={"profile_id": "shopping_agent"}).json()["total"] == 0


def test_health_demo_allergy_pending_until_consent(client: TestClient):
    body = _ingest(client, "health_context_demo")
    assert body["stored_ids"] == [] and len(body["requires_confirmation"]) == 1
    assert _memories(client, "health_context_demo", "active") == []
    mem_id = body["requires_confirmation"][0]
    assert client.post(f"/memories/{mem_id}/approve").status_code == 403
    assert _memories(client, "health_context_demo", "active") == []
    assert client.post(f"/memories/{mem_id}/approve", json={"grant_consent": True}).status_code == 200
    active = _memories(client, "health_context_demo", "active")
    assert [m["category"] for m in active] == ["allergy"]
    assert active[0]["consent_status"] == "granted"


def test_budget_change_keeps_single_active_and_version(client: TestClient, conn):
    _ingest(client, "travel_agent")
    _ingest(client, "travel_agent", "ahora mi presupuesto de viaje es 3.000.000 COP")
    budgets = [m for m in _memories(client, "travel_agent", "active") if m["category"] == "travel_budget"]
    assert len(budgets) == 1 and budgets[0]["value"] == "3000000 COP"
    versions = versions_repo.list_versions(conn, budgets[0]["id"])
    assert [v.previous_value for v in versions] == ["2000000 COP"]


def test_data_persists_after_reopening_app(settings: Settings):
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as first:
        _ingest(first, "travel_agent")
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as second:
        assert _categories(second, "travel_agent") == {"destination", "travel_budget"}


def _ask(client: TestClient, profile_id: str, query: str) -> dict:
    resp = client.post("/memories/retrieve", json={"profile_id": profile_id, "query": query})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _retrieved(client: TestClient, profile_id: str, query: str) -> set[str]:
    return {r["memory"]["category"] for r in _ask(client, profile_id, query)["memories"]}


def _full_demo(client: TestClient) -> str:
    """Ingesta el mensaje de la demo en los 4 perfiles; devuelve el id de la alergia pendiente."""
    for profile in ("travel_agent", "tutor_agent", "shopping_agent"):
        _ingest(client, profile)
    return _ingest(client, "health_context_demo")["requires_confirmation"][0]


def _assert_demo_retrieval(client: TestClient) -> None:
    query = "Medellín presupuesto de viaje carrera Ingeniería alergia penicilina"
    travel = _retrieved(client, "travel_agent", query)
    assert travel == {"destination", "travel_budget"}  # ni carrera ni alergia
    assert _retrieved(client, "tutor_agent", query) == {"academic_program"}
    assert _retrieved(client, "shopping_agent", query) == set()  # nada fuera de su política
    for result in _ask(client, "travel_agent", query)["memories"]:
        assert result["reason"]  # recuperación con explicación


def test_retrieval_explains_and_respects_profile(client: TestClient):
    mem_id = _full_demo(client)
    _assert_demo_retrieval(client)
    # La alergia solo se recupera tras aprobar con consentimiento.
    query = "alergia penicilina"
    assert _retrieved(client, "health_context_demo", query) == set()
    assert client.post(f"/memories/{mem_id}/approve", json={"grant_consent": True}).status_code == 200
    assert _retrieved(client, "health_context_demo", query) == {"allergy"}
    assert "allergy" not in _retrieved(client, "travel_agent", query)
    # Tras el cambio de presupuesto se recupera el valor nuevo (y solo ese).
    _ingest(client, "travel_agent", "ahora mi presupuesto de viaje es 3.000.000 COP")
    budgets = [
        r["memory"]
        for r in _ask(client, "travel_agent", "presupuesto de viaje")["memories"]
        if r["memory"]["category"] == "travel_budget"
    ]
    assert [b["value"] for b in budgets] == ["3000000 COP"]
    # Una consulta libre nueva con perfil elegido funciona.
    assert "destination" in _retrieved(client, "travel_agent", "¿dónde vivo? Medellín")


def test_archive_removes_memory_from_retrieval(client: TestClient):
    _ingest(client, "travel_agent")
    found = _ask(client, "travel_agent", "presupuesto de viaje")["memories"]
    budget = next(r["memory"] for r in found if r["memory"]["category"] == "travel_budget")
    assert client.post(f"/memories/{budget['id']}/archive", json={"reason": "demo"}).status_code == 200
    assert "travel_budget" not in _retrieved(client, "travel_agent", "presupuesto de viaje")
    assert _memories(client, "travel_agent", "archived")[0]["id"] == budget["id"]


def test_demo_retrieval_survives_reopening_app(settings: Settings):
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as first:
        mem_id = _full_demo(first)
        assert first.post(
            f"/memories/{mem_id}/approve", json={"grant_consent": True}
        ).status_code == 200
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as second:
        _assert_demo_retrieval(second)
        assert _retrieved(second, "health_context_demo", "alergia penicilina") == {"allergy"}
