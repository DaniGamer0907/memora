from __future__ import annotations

from fastapi.testclient import TestClient

from memora.config import Settings
from memora.db.connection import get_conn
from memora.main import create_app
from memora.repositories import events as events_repo

POLICY = {"allow_categories": ["destination"], "deny_categories": ["health"]}


def _create(client: TestClient, name: str = "Agente de Viajes Ñandú", **extra):
    return client.post("/profiles", json={"name": name, "policy": POLICY, **extra})


def test_crear_perfil_genera_slug_y_evento(client: TestClient, settings: Settings) -> None:
    response = _create(client)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "agente_de_viajes_nandu"
    assert body["policy"]["allow_categories"] == ["destination"]
    assert body["created_at"] == body["updated_at"]

    conn = get_conn(settings.database_path)
    try:
        events, total = events_repo.list_events(conn, event_type="profile_created")
    finally:
        conn.close()
    assert total == 1 and events[0].profile_id == body["id"]


def test_perfil_duplicado_devuelve_409(client: TestClient) -> None:
    assert _create(client).status_code == 201
    assert _create(client).status_code == 409


def test_actualizar_politica_y_updated_at(client: TestClient, settings: Settings) -> None:
    created = _create(client).json()
    new_policy = {"allow_categories": ["destination", "budget"], "max_retrieval": 8}
    response = client.patch(f"/profiles/{created['id']}", json={"policy": new_policy})
    assert response.status_code == 200
    body = response.json()
    assert body["policy"]["allow_categories"] == ["destination", "budget"]
    assert body["policy"]["max_retrieval"] == 8
    assert body["name"] == created["name"]
    assert body["updated_at"] >= created["updated_at"]
    assert body["created_at"] == created["created_at"]

    conn = get_conn(settings.database_path)
    try:
        _, total = events_repo.list_events(conn, event_type="profile_updated")
    finally:
        conn.close()
    assert total == 1


def test_actualizar_perfil_inexistente_404(client: TestClient) -> None:
    assert client.patch("/profiles/no_existe", json={"name": "X"}).status_code == 404


def test_categoria_en_allow_y_deny_422(client: TestClient) -> None:
    bad = {"allow_categories": ["health"], "deny_categories": ["health"]}
    assert client.post("/profiles", json={"name": "Malo", "policy": bad}).status_code == 422
    created = _create(client).json()
    assert client.patch(f"/profiles/{created['id']}", json={"policy": bad}).status_code == 422
    # el perfil no cambió
    listed = {p["id"]: p for p in client.get("/profiles").json()}
    assert listed[created["id"]]["policy"]["deny_categories"] == ["health"]


def test_nombre_vacio_422(client: TestClient) -> None:
    assert client.post("/profiles", json={"name": "", "policy": POLICY}).status_code == 422


def test_persiste_tras_reinicio(settings: Settings) -> None:
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as first:
        created = _create(first).json()
        first.patch(f"/profiles/{created['id']}", json={"description": "viajes"})
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as second:
        listed = {p["id"]: p for p in second.get("/profiles").json()}
    assert listed[created["id"]]["description"] == "viajes"
    assert listed[created["id"]]["policy"]["deny_categories"] == ["health"]
