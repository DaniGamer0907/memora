"""Edición de recuerdos con versionado y política (PATCH /memories/{id})."""

from __future__ import annotations

import json
import sqlite3

from fastapi.testclient import TestClient

BUDGET = "Mi presupuesto de viaje es 2.000.000 COP"


def _ingest_one(client: TestClient, profile_id: str, text: str) -> str:
    body = client.post("/memories/ingest", json={"profile_id": profile_id, "text": text}).json()
    return (body["stored_ids"] or body["requires_confirmation"])[0]


def _patch_policy(db_path, profile_id: str, **changes) -> None:
    conn = sqlite3.connect(str(db_path))
    row = conn.execute("SELECT policy_json FROM agent_profiles WHERE id = ?", (profile_id,))
    policy = json.loads(row.fetchone()[0])
    policy.update(changes)
    conn.execute(
        "UPDATE agent_profiles SET policy_json = ? WHERE id = ?", (json.dumps(policy), profile_id)
    )
    conn.commit()
    conn.close()


def test_edit_value_records_version(client: TestClient):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    resp = client.patch(
        f"/memories/{mid}", json={"value": "3000000 COP", "change_reason": "Subió el presupuesto"}
    )
    assert resp.status_code == 200 and resp.json()["value"] == "3000000 COP"
    versions = client.get(f"/memories/{mid}/versions").json()["versions"]
    assert len(versions) == 1
    assert versions[0]["previous_value"] == "2000000 COP"
    assert versions[0]["new_value"] == "3000000 COP"
    assert versions[0]["change_reason"] == "Subió el presupuesto"
    assert versions[0]["source"]


def test_edit_content_records_version_and_importance_does_not(client: TestClient):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    client.patch(f"/memories/{mid}", json={"importance": 0.9})
    assert client.get(f"/memories/{mid}/versions").json()["versions"] == []
    client.patch(f"/memories/{mid}", json={"content": "Presupuesto editado"})
    versions = client.get(f"/memories/{mid}/versions").json()["versions"]
    assert len(versions) == 1 and versions[0]["new_value"] == "Presupuesto editado"


def test_versions_oldest_first(client: TestClient):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    for value in ("a", "b", "c"):
        client.patch(f"/memories/{mid}", json={"value": value})
    news = [v["new_value"] for v in client.get(f"/memories/{mid}/versions").json()["versions"]]
    assert news == ["a", "b", "c"]


def test_category_change_allowed_recalculates_ttl(client: TestClient):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    before = client.get("/memories", params={"profile_id": "travel_agent"}).json()["items"][0]
    resp = client.patch(f"/memories/{mid}", json={"category": "travel_preferences"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "travel_preferences"
    assert before["expires_at"] is not None and body["expires_at"] is None  # sin retención


def test_category_change_denied(client: TestClient):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    for category in ("academic_progress", "no_existe"):  # denylist y fuera de allowlist
        assert client.patch(f"/memories/{mid}", json={"category": category}).status_code == 403
    mem = client.get("/memories", params={"profile_id": "travel_agent"}).json()["items"][0]
    assert mem["category"] == "travel_budget"


def test_shared_scope_denied_without_permission(client: TestClient):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    assert client.patch(f"/memories/{mid}", json={"scope": "shared"}).status_code == 403


def test_shared_scope_allowed_when_profile_permits(client: TestClient, db_path):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    _patch_policy(db_path, "travel_agent", allow_shared_scope=True)
    resp = client.patch(f"/memories/{mid}", json={"scope": "shared"})
    assert resp.status_code == 200 and resp.json()["scope"] == "shared"


def test_cannot_downgrade_sensitivity_by_moving_category(client: TestClient, db_path):
    # El perfil permite además una categoría normal: aun así el dato de salud no puede "limpiarse".
    _patch_policy(
        db_path, "health_context_demo", allow_categories=["health", "allergy", "notes"]
    )
    mid = _ingest_one(client, "health_context_demo", "Tengo alergia a la penicilina")
    mem = client.get("/memories", params={"profile_id": "health_context_demo"}).json()["items"][0]
    assert mem["id"] == mid and mem["sensitivity"] == "health_sensitive"
    approved = client.post(f"/memories/{mid}/approve", json={"grant_consent": True})
    assert approved.status_code == 200
    resp = client.patch(f"/memories/{mid}", json={"category": "notes"})
    assert resp.status_code == 403
    mem = client.get("/memories", params={"profile_id": "health_context_demo"}).json()["items"][0]
    assert mem["sensitivity"] == "health_sensitive" and mem["category"] == "allergy"


def test_edit_errors(client: TestClient):
    assert client.patch("/memories/mem_nope", json={"value": "x"}).status_code == 404
    mid = _ingest_one(client, "travel_agent", BUDGET)
    assert client.patch(f"/memories/{mid}", json={}).status_code == 422
    assert client.patch(f"/memories/{mid}", json={"importance": 5}).status_code == 422
    client.post(f"/memories/{mid}/archive")
    assert client.patch(f"/memories/{mid}", json={"value": "x"}).status_code == 409


def test_edit_event_has_no_content(client: TestClient, conn):
    mid = _ingest_one(client, "travel_agent", BUDGET)
    client.patch(f"/memories/{mid}", json={"value": "secreto-9999 COP", "content": "texto-raro-xyz"})
    rows = conn.execute("SELECT * FROM memory_events WHERE event_type = 'memory_edited'").fetchall()
    assert len(rows) == 1
    blob = " ".join(str(v) for v in dict(rows[0]).values())
    assert "secreto-9999" not in blob and "texto-raro-xyz" not in blob
    assert mid in rows[0]["memory_ids_json"]
