"""Ingesta y aprobación por la API (BD temporal, extractor determinista)."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from memora.repositories import versions as versions_repo


def _ingest(client: TestClient, profile_id: str, text: str, **extra):
    return client.post(
        "/memories/ingest", json={"profile_id": profile_id, "text": text, **extra}
    )


def _events(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM memory_events").fetchall()


def test_ingest_profile_not_found(client: TestClient):
    resp = _ingest(client, "no_existe", "Me mudé a Medellín")
    assert resp.status_code == 404


def test_ingest_text_without_facts(client: TestClient):
    resp = _ingest(client, "travel_agent", "Hola, ¿qué tal el clima hoy?")
    assert resp.status_code == 200
    body = resp.json()
    assert body["candidates"] == [] and body["stored_ids"] == []
    assert body["extractor"] == "deterministic" and body["is_test_extractor"] is True


def test_ingest_creates_active_memory(client: TestClient):
    body = _ingest(client, "travel_agent", "Mi presupuesto de viaje es 2.000.000 COP").json()
    assert len(body["stored_ids"]) == 1 and body["requires_confirmation"] == []
    cand = body["candidates"][0]
    assert cand["policy_decision"] == "allow" and cand["memory_id"] == body["stored_ids"][0]
    mem = client.get("/memories", params={"profile_id": "travel_agent"}).json()["items"][0]
    assert mem["status"] == "active" and mem["value"] == "2000000 COP"
    assert mem["expires_at"] is not None  # retención de 90 días


def test_ingest_duplicate_not_recreated(client: TestClient):
    text = "Mi presupuesto de viaje es 2.000.000 COP"
    first = _ingest(client, "travel_agent", text).json()
    second = _ingest(client, "travel_agent", text).json()
    assert second["stored_ids"] == []
    assert second["candidates"][0]["memory_id"] == first["stored_ids"][0]
    assert client.get("/memories").json()["total"] == 1


def test_ingest_update_registers_version(client: TestClient, conn: sqlite3.Connection):
    first = _ingest(client, "travel_agent", "Mi presupuesto de viaje es 2.000.000 COP").json()
    second = _ingest(client, "travel_agent", "Ahora mi presupuesto de viaje es 3.000.000 COP").json()
    mem_id = first["stored_ids"][0]
    assert second["stored_ids"] == [mem_id]
    items = client.get("/memories", params={"profile_id": "travel_agent"}).json()["items"]
    assert len(items) == 1 and items[0]["value"] == "3000000 COP"
    versions = versions_repo.list_versions(conn, mem_id)
    assert len(versions) == 1
    assert versions[0].previous_value == "2000000 COP" and versions[0].new_value == "3000000 COP"


def test_ingest_require_approval_then_approve(client: TestClient):
    body = _ingest(
        client, "travel_agent", "Mi presupuesto de viaje es 2.000.000 COP", require_approval=True
    ).json()
    assert body["stored_ids"] == [] and len(body["requires_confirmation"]) == 1
    mem_id = body["requires_confirmation"][0]
    assert body["candidates"][0]["policy_decision"] == "require_approval"
    # un pendiente repetido no se duplica
    again = _ingest(
        client, "travel_agent", "Mi presupuesto de viaje es 2.000.000 COP", require_approval=True
    ).json()
    assert again["requires_confirmation"] == [mem_id]
    assert client.get("/memories").json()["total"] == 1

    resp = client.post(f"/memories/{mem_id}/approve")
    assert resp.status_code == 200 and resp.json()["status"] == "active"
    assert client.post(f"/memories/{mem_id}/approve").status_code == 409
    assert client.post("/memories/mem_nope/approve").status_code == 404


def test_approve_sensitive_requires_consent(client: TestClient):
    body = _ingest(client, "health_context_demo", "Tengo alergia a la penicilina").json()
    mem_id = body["requires_confirmation"][0]
    cand = body["candidates"][0]
    assert cand["policy_decision"] == "require_consent" and body["stored_ids"] == []
    pending = client.get("/memories", params={"status": "pending"}).json()["items"][0]
    assert pending["consent_status"] == "pending"

    denied = client.post(f"/memories/{mem_id}/approve", json={"grant_consent": False})
    assert denied.status_code == 403 and "consentimiento" in denied.json()["detail"]
    assert client.get("/memories", params={"status": "pending"}).json()["total"] == 1

    ok = client.post(f"/memories/{mem_id}/approve", json={"grant_consent": True})
    assert ok.status_code == 200
    assert ok.json()["status"] == "active" and ok.json()["consent_status"] == "granted"


def test_profiles_are_isolated(client: TestClient):
    _ingest(client, "travel_agent", "Mi presupuesto de viaje es 2.000.000 COP")
    assert client.get("/memories", params={"profile_id": "tutor_agent"}).json()["total"] == 0
    assert client.get("/memories", params={"profile_id": "travel_agent"}).json()["total"] == 1


def test_list_filters_and_q_lexical_search(client: TestClient):
    _ingest(client, "travel_agent", "Me mudé a Medellín y mi presupuesto de viaje es 2.000.000 COP")
    by_cat = client.get("/memories", params={"category": "destination"}).json()
    assert by_cat["total"] == 1
    assert client.get("/memories", params={"limit": 1}).json()["items"].__len__() == 1
    found = client.get("/memories", params={"q": "viaje"})
    assert found.status_code == 200
    assert [m["category"] for m in found.json()["items"]] == ["travel_budget"]
    assert client.get("/memories", params={"q": "medellin"}).json()["total"] == 1
    assert client.get("/memories", params={"q": "zzzinexistente"}).json()["total"] == 0


def test_events_never_contain_text_or_sensitive_data(client: TestClient, conn: sqlite3.Connection):
    text = "Me mudé a Medellín, mi presupuesto de viaje es 2.000.000 COP y tengo alergia a la penicilina"
    _ingest(client, "travel_agent", text)  # alergia denegada
    body = _ingest(client, "health_context_demo", text).json()  # alergia pendiente
    client.post(f"/memories/{body['requires_confirmation'][0]}/approve", json={"grant_consent": True})
    rows = _events(conn)
    assert rows
    blob = " ".join(str(tuple(r)) for r in rows).lower()
    for forbidden in ("penicilina", "penicillin", "medellín", "medellin", "mudé", text.lower()):
        assert forbidden not in blob
    # no se guarda la conversación completa en ninguna tabla
    for table in ("memories", "memory_versions", "memory_events"):
        dump = " ".join(str(tuple(r)) for r in conn.execute(f"SELECT * FROM {table}")).lower()
        assert text.lower() not in dump
