"""GET /events: listado, filtros, orden y ausencia de contenido."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

BUDGET = "Mi presupuesto de viaje es 2.000.000 COP"


def _scenario(client: TestClient) -> str:
    body = client.post(
        "/memories/ingest", json={"profile_id": "travel_agent", "text": BUDGET}
    ).json()
    mid = body["stored_ids"][0]
    client.patch(f"/memories/{mid}", json={"value": "valor-privado-555"})
    client.post(f"/memories/{mid}/archive", json={"reason": "cerrado"})
    client.post(
        "/memories/ingest",
        json={"profile_id": "shopping_agent", "text": "Mi presupuesto de compras es 500.000 COP"},
    )
    return mid


def test_events_listing_and_order(client: TestClient):
    _scenario(client)
    body = client.get("/events").json()
    assert body["total"] == len(body["items"]) >= 5
    stamps = [e["created_at"] for e in body["items"]]
    assert stamps == sorted(stamps, reverse=True)
    assert body["items"][0]["event_type"] == "ingest"  # el más reciente primero


def test_events_filters(client: TestClient):
    mid = _scenario(client)
    by_profile = client.get("/events", params={"profile_id": "shopping_agent"}).json()
    assert by_profile["items"]
    assert all(e["profile_id"] == "shopping_agent" for e in by_profile["items"])
    by_type = client.get("/events", params={"event_type": "memory_archived"}).json()
    assert by_type["total"] == 1 and by_type["items"][0]["memory_ids"] == [mid]
    by_mem = client.get("/events", params={"memory_id": mid}).json()
    types = [e["event_type"] for e in by_mem["items"]]
    assert types == ["memory_archived", "memory_edited", "memory_created"]
    combo = client.get("/events", params={"memory_id": mid, "event_type": "memory_edited"}).json()
    assert combo["total"] == 1


def test_events_pagination(client: TestClient):
    _scenario(client)
    full = client.get("/events").json()
    page = client.get("/events", params={"limit": 2, "offset": 1}).json()
    assert page["total"] == full["total"]
    assert [e["id"] for e in page["items"]] == [e["id"] for e in full["items"][1:3]]
    assert client.get("/events", params={"limit": 0}).status_code == 422


def test_events_never_contain_content(client: TestClient):
    _scenario(client)
    first = client.get("/memories").json()["items"][0]["id"]
    client.delete(f"/memories/{first}")
    dump = json.dumps(client.get("/events", params={"limit": 200}).json(), ensure_ascii=False)
    for forbidden in ("valor-privado-555", "2000000", "presupuesto de viaje", "500.000"):
        assert forbidden not in dump
