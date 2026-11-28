"""Archivar, eliminar y expirar recuerdos."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from memora.lifecycle import service as lifecycle

BUDGET = "Mi presupuesto de viaje es 2.000.000 COP"


def _ingest_one(client: TestClient, text: str = BUDGET, profile_id: str = "travel_agent") -> str:
    body = client.post("/memories/ingest", json={"profile_id": profile_id, "text": text}).json()
    return body["stored_ids"][0]


def test_archive_and_idempotent(client: TestClient, conn):
    mid = _ingest_one(client)
    resp = client.post(f"/memories/{mid}/archive", json={"reason": "ya no aplica"})
    assert resp.status_code == 200 and resp.json()["status"] == "archived"
    again = client.post(f"/memories/{mid}/archive")
    assert again.status_code == 200 and again.json()["status"] == "archived"
    n = conn.execute(
        "SELECT COUNT(*) FROM memory_events WHERE event_type = 'memory_archived'"
    ).fetchone()[0]
    assert n == 1  # la segunda llamada no duplica el evento
    assert client.get("/memories", params={"status": "archived"}).json()["total"] == 1


def test_archive_not_found(client: TestClient):
    assert client.post("/memories/mem_nope/archive").status_code == 404


def test_delete_removes_everything(client: TestClient, conn):
    mid = _ingest_one(client)
    client.patch(
        f"/memories/{mid}", json={"value": "valor-unico-777", "content": "contenido-unico-888"}
    )
    resp = client.delete(f"/memories/{mid}")
    assert resp.status_code == 200 and resp.json() == {"id": mid, "deleted": True}

    assert conn.execute("SELECT COUNT(*) FROM memories WHERE id = ?", (mid,)).fetchone()[0] == 0
    versions = conn.execute(
        "SELECT COUNT(*) FROM memory_versions WHERE memory_id = ?", (mid,)
    ).fetchone()[0]
    assert versions == 0
    for table in ("memories", "memory_versions", "memory_events"):
        for col in [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]:
            for needle in ("valor-unico-777", "contenido-unico-888", "2000000 COP"):
                hit = conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE CAST({col} AS TEXT) LIKE ?",
                    (f"%{needle}%",),
                ).fetchone()[0]
                assert hit == 0, (table, col, needle)
    assert conn.execute("SELECT COUNT(*) FROM memories_fts").fetchone()[0] == 0
    fts_hit = conn.execute(
        "SELECT COUNT(*) FROM memories_fts WHERE memories_fts MATCH 'contenido'"
    ).fetchone()[0]
    assert fts_hit == 0

    events = conn.execute(
        "SELECT * FROM memory_events WHERE event_type = 'memory_deleted'"
    ).fetchall()
    assert len(events) == 1 and mid in events[0]["memory_ids_json"]
    assert events[0]["profile_id"] == "travel_agent"
    assert "travel_budget" in events[0]["details_json"]
    assert client.get(f"/memories/{mid}/versions").status_code == 404


def test_delete_not_found(client: TestClient):
    assert client.delete("/memories/mem_nope").status_code == 404


def test_expire_due_with_fixed_now(client: TestClient, conn):
    mid = _ingest_one(client)  # travel_budget: 90 días
    base = datetime.now(timezone.utc)
    assert lifecycle.expire_due(conn, now=base + timedelta(days=30)) == 0
    assert lifecycle.expire_due(conn, now=base + timedelta(days=91)) == 1
    conn.commit()
    status = conn.execute("SELECT status FROM memories WHERE id = ?", (mid,)).fetchone()[0]
    assert status == "expired"
    assert lifecycle.expire_due(conn, now=base + timedelta(days=200)) == 0  # ya no está activo
    events = conn.execute(
        "SELECT * FROM memory_events WHERE event_type = 'memory_expired'"
    ).fetchall()
    assert len(events) == 1 and mid in events[0]["memory_ids_json"]
    # Un expirado no es editable pero sí archivable.
    assert client.patch(f"/memories/{mid}", json={"value": "x"}).status_code == 409
    assert client.post(f"/memories/{mid}/archive").status_code == 200


def test_expire_ignores_memories_without_ttl(client: TestClient, conn):
    body = client.post(
        "/memories/ingest",
        json={"profile_id": "travel_agent", "text": "Prefiero hoteles tranquilos"},
    ).json()
    assert body["stored_ids"]
    far = datetime.now(timezone.utc) + timedelta(days=5000)
    assert lifecycle.expire_due(conn, now=far) == 0
