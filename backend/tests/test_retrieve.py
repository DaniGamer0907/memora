"""Tests de retrieve (P1): filtros duros, léxico saneado, score y privacidad."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from memora.db.connection import get_conn
from memora.domain.enums import ConsentStatus, MemoryStatus
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo
from memora.retrieval.lexical import build_match_query, tokenize_query
from memora.retrieval.service import ProfileNotFound, RetrieveOptions, retrieve

DEMO = json.loads(
    (Path(__file__).resolve().parents[2] / "examples" / "demo_dataset.json").read_text(
        encoding="utf-8"
    )
)
MESSAGE = DEMO["ingest_message"]


@pytest.fixture
def db(client: TestClient, db_path: Path) -> Iterator[sqlite3.Connection]:
    """Conexión directa a la misma BD que usa el cliente (perfiles ya sembrados)."""
    connection = get_conn(db_path)
    yield connection
    connection.close()


def ingest(client: TestClient, profile_id: str, text: str = MESSAGE, **extra) -> dict:
    resp = client.post("/memories/ingest", json={"profile_id": profile_id, "text": text, **extra})
    assert resp.status_code == 200, resp.text
    return resp.json()


def ask(client: TestClient, profile_id: str, query: str, **extra) -> dict:
    resp = client.post(
        "/memories/retrieve", json={"profile_id": profile_id, "query": query, **extra}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def categories(body: dict) -> set[str]:
    return {item["memory"]["category"] for item in body["memories"]}


def add(db, profile_id: str, category: str, content: str, **kw):
    policy = profiles_repo.get_profile(db, profile_id).policy
    memory = memories_repo.insert_memory(
        db,
        profile_id=profile_id,
        scope=kw.get("scope", "profile"),
        kind=kw.get("kind", "semantic"),
        category=category,
        canonical_key=None,
        subject=None,
        predicate=None,
        value=None,
        content=content,
        importance=kw.get("importance", 0.8),
        confidence=0.9,
        sensitivity="normal",
        consent_status=kw.get("consent_status", "not_required"),
        source="test",
        status=kw.get("status", "active"),
        expires_at=kw.get("expires_at"),
    )
    db.commit()
    assert policy is not None
    return memory


@pytest.fixture
def populated(client: TestClient) -> None:
    for profile in ("travel_agent", "tutor_agent"):
        ingest(client, profile)


# ------------------------------------------------------------ aislamiento


def test_travel_ve_viaje_pero_no_carrera_ni_alergia(client, populated):
    body = ask(client, "travel_agent", "Organiza un viaje con el presupuesto disponible")
    assert categories(body) == {"destination", "travel_budget"}
    text = json.dumps(body, ensure_ascii=False).lower()
    assert "ingeniería" not in text and "penicilina" not in text


def test_tutor_no_ve_presupuesto(client, populated):
    body = ask(client, "tutor_agent", "¿Qué carrera estudio? y mi presupuesto de viaje")
    assert categories(body) == {"academic_program"}
    assert body["blocked_count"] == 0


def test_shopping_no_ve_nada_ajeno(client, populated):
    body = ask(client, "shopping_agent", "Sugiere un portátil dentro de mi presupuesto")
    assert body["memories"] == []
    assert body["blocked_count"] == 0  # ni siquiera se cuenta lo de otros perfiles
    assert body["context_text"] is None


def test_scope_shared_solo_con_politica(client, db):
    shared = add(db, "travel_agent", "destination", "Vive en Cali", scope="shared")
    assert ask(client, "tutor_agent", "ciudad")["memories"] == []  # tutor no allow_shared
    own = ask(client, "travel_agent", "ciudad")
    assert [m["memory"]["id"] for m in own["memories"]] == [shared.id]


def test_perfil_inexistente_404(client, db):
    resp = client.post("/memories/retrieve", json={"profile_id": "nope", "query": "algo"})
    assert resp.status_code == 404
    with pytest.raises(ProfileNotFound):
        retrieve(db, profile_id="nope", query="algo")


# ------------------------------------------------------------ filtros duros


def test_sensible_pendiente_no_se_recupera_hasta_aprobar_con_consentimiento(client):
    data = ingest(client, "health_context_demo")
    pending = data["requires_confirmation"]
    assert len(pending) == 1
    body = ask(client, "health_context_demo", "¿Qué alergia reportó DemoUser?")
    assert body["memories"] == []
    assert body["blocked_count"] == 1
    assert body["exclusions"][0]["count"] == 1
    assert "penicilina" not in json.dumps(body).lower()

    client.post(f"/memories/{pending[0]}/approve", json={"grant_consent": True})
    body = ask(client, "health_context_demo", "¿Qué alergia reportó DemoUser?")
    assert [m["memory"]["id"] for m in body["memories"]] == pending
    assert body["blocked_count"] == 0


def test_aprobacion_sin_consentimiento_sigue_bloqueada(client):
    pending = ingest(client, "health_context_demo")["requires_confirmation"]
    resp = client.post(f"/memories/{pending[0]}/approve", json={"grant_consent": False})
    assert resp.status_code == 403
    assert ask(client, "health_context_demo", "alergia")["memories"] == []


def test_consentimiento_revocado_o_denegado_no_se_recupera(client, db):
    mem = add(db, "travel_agent", "destination", "Vive en Cali", consent_status="revoked")
    assert ask(client, "travel_agent", "ciudad")["memories"] == []
    memories_repo.update_memory_fields(db, mem.id, consent_status=ConsentStatus.GRANTED)
    db.commit()
    assert len(ask(client, "travel_agent", "ciudad")["memories"]) == 1


@pytest.mark.parametrize("status", ["archived", "deleted", "superseded", "expired"])
def test_estado_no_activo_no_se_recupera(client, db, status):
    mem = add(db, "travel_agent", "destination", "Vive en Cali")
    assert len(ask(client, "travel_agent", "ciudad")["memories"]) == 1
    memories_repo.set_status(db, mem.id, MemoryStatus(status))
    db.commit()
    assert ask(client, "travel_agent", "ciudad")["memories"] == []


def test_expirado_por_fecha_no_se_recupera(client, db):
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat().replace("+00:00", "Z")
    add(db, "travel_agent", "destination", "Vive en Cali", expires_at=past)
    ok = add(db, "travel_agent", "destination", "Vive en Bogotá", expires_at=future)
    body = ask(client, "travel_agent", "ciudad")
    assert [m["memory"]["id"] for m in body["memories"]] == [ok.id]
    assert body["blocked_count"] == 1


def test_categoria_retirada_de_la_politica_deja_de_recuperarse(client, db):
    add(db, "travel_agent", "destination", "Vive en Cali")
    assert len(ask(client, "travel_agent", "ciudad")["memories"]) == 1
    profile = profiles_repo.get_profile(db, "travel_agent")
    policy = profile.policy.model_copy(
        update={"allow_categories": [c for c in profile.policy.allow_categories if c != "destination"]}
    )
    db.execute(
        "UPDATE agent_profiles SET policy_json = ? WHERE id = 'travel_agent'",
        (policy.model_dump_json(),),
    )
    db.commit()
    body = ask(client, "travel_agent", "ciudad")
    assert body["memories"] == []
    assert body["blocked_count"] == 1


def test_un_score_alto_no_compensa_un_filtro(client, db):
    """Coincidencia exacta e importancia máxima, pero archivado: sigue fuera."""
    mem = add(db, "travel_agent", "destination", "Medellín ciudad destino", importance=1.0)
    memories_repo.set_status(db, mem.id, MemoryStatus.ARCHIVED)
    db.commit()
    assert ask(client, "travel_agent", "Medellín ciudad destino")["memories"] == []


# ------------------------------------------------------------ FTS5 saneado


@pytest.mark.parametrize(
    "query",
    ['"', 'viaje "presupuesto', "presu*", "(viaje", "viaje:", "a-b", "viaje OR", "NOT", "NEAR(a b)",
     "' ; DROP TABLE memories; --", "^ { } [ ] \\ ~", "***", "AND OR NOT", "ciudad -medellin"],
)
def test_consultas_con_caracteres_especiales_no_fallan(client, populated, query):
    resp = client.post("/memories/retrieve", json={"profile_id": "travel_agent", "query": query})
    assert resp.status_code == 200, resp.text
    listing = client.get("/memories", params={"q": query, "profile_id": "travel_agent"})
    assert listing.status_code == 200, listing.text


def test_match_query_solo_contiene_terminos_entre_comillas():
    terms = tokenize_query('viaje" OR memory_id:* NEAR(x) -presupuesto')
    match = build_match_query(terms)
    assert all(t.isalnum() for t in terms)
    assert match.count('"') == 2 * len(terms)
    assert tokenize_query('"*()-') == []


def test_listado_con_q_usa_busqueda_lexical(client, populated):
    resp = client.get("/memories", params={"q": "presupuesto", "profile_id": "travel_agent"})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert [i["category"] for i in items] == ["travel_budget"]
    assert resp.json()["total"] == 1
    assert client.get("/memories", params={"q": "???"}).json() == {"items": [], "total": 0}


# ------------------------------------------------------------ relevancia y score


def test_consulta_libre_nueva_en_espanol(client, populated):
    """Sin palabras compartidas con el contenido: la intención aporta la ciudad."""
    body = ask(client, "travel_agent", "Quiero reservar vuelos y hotel para las vacaciones")
    assert "destination" in categories(body)
    assert all(m["reason"] for m in body["memories"])


def test_consulta_academica_tutor(client, populated):
    body = ask(client, "tutor_agent", "¿Qué carrera estudio?")
    assert [m["memory"]["category"] for m in body["memories"]] == ["academic_program"]
    top = body["memories"][0]
    assert top["score_components"]["lexical_similarity"] > 0
    assert top["score_components"]["profile_relevance"] > 0


def test_consulta_irrelevante_no_devuelve_recuerdos(client, populated):
    body = ask(client, "travel_agent", "receta de arepas con queso")
    assert body["memories"] == []


def test_top_k_y_por_defecto_del_perfil(client, db):
    for i in range(8):
        add(db, "travel_agent", "destination", f"Ciudad favorita número {i}: Lugar{i}")
    assert len(ask(client, "travel_agent", "ciudad favorita")["memories"]) == 5  # max_retrieval
    assert len(ask(client, "travel_agent", "ciudad favorita", top_k=2)["memories"]) == 2
    assert len(ask(client, "travel_agent", "ciudad favorita", top_k=8)["memories"]) == 8


def test_desglose_de_score_en_rango_y_ordenado(client, populated):
    body = ask(client, "travel_agent", "Organiza un viaje con el presupuesto disponible")
    assert body["retrieval_mode"] == "lexical"
    scores = [m["score"] for m in body["memories"]]
    assert scores == sorted(scores, reverse=True)
    for item in body["memories"]:
        assert 0 <= item["score"] <= 1
        comps = item["score_components"]
        assert comps["semantic_similarity"] is None
        assert 0 <= comps["graph_activation"] <= 1  # C: puede haber activación de vecinos
        for name, value in comps.items():
            if value is not None:
                assert 0 <= value <= 1, name
        assert item["reason"]


def test_recencia_depende_de_la_categoria(client, db):
    """Dato estable (sin TTL) conserva recencia aunque sea antiguo; uno con TTL la pierde."""
    stable = add(db, "travel_agent", "travel_preferences", "Prefiere playa")
    ttl = add(db, "travel_agent", "travel_dates", "Viaja en marzo")
    old = (datetime.now(timezone.utc) - timedelta(days=80)).isoformat().replace("+00:00", "Z")
    db.execute("UPDATE memories SET updated_at = ? WHERE id IN (?, ?)", (old, stable.id, ttl.id))
    db.commit()
    body = ask(client, "travel_agent", "preferencias de viaje fechas")
    by_id = {m["memory"]["id"]: m["score_components"]["recency"] for m in body["memories"]}
    assert by_id[stable.id] == 1.0
    assert by_id[ttl.id] < 0.5


def test_access_count_y_ultimo_acceso_se_actualizan(client, db):
    mem = add(db, "travel_agent", "destination", "Vive en Cali")
    first = ask(client, "travel_agent", "ciudad")
    assert first["memories"][0]["memory"]["access_count"] == 0
    second = ask(client, "travel_agent", "ciudad")
    assert second["memories"][0]["memory"]["access_count"] == 1
    stored = memories_repo.get_memory(db, mem.id)
    assert stored.access_count == 2 and stored.last_accessed_at is not None


# ------------------------------------------------------------ privacidad / eventos


def test_ni_respuesta_ni_eventos_contienen_contenido_bloqueado(client, db):
    ingest(client, "travel_agent")
    ingest(client, "health_context_demo")  # alergia pendiente
    secret = add(db, "travel_agent", "destination", "Secretoarchivado zzz", status="archived")
    query = "frasesecretadelaconsulta viaje"
    body = ask(client, "travel_agent", query)
    blob = json.dumps(body, ensure_ascii=False).lower()
    assert "secretoarchivado" not in blob and "penicilina" not in blob
    assert body["blocked_count"] == 1
    assert all(set(e) == {"reason", "count"} for e in body["exclusions"])

    rows = db.execute("SELECT * FROM memory_events WHERE event_type = 'retrieval'").fetchall()
    assert rows
    events_blob = json.dumps([dict(r) for r in rows], ensure_ascii=False).lower()
    assert secret.id not in events_blob
    for forbidden in ("secretoarchivado", "penicilina", "frasesecretadelaconsulta", "medellín"):
        assert forbidden not in events_blob
    details = json.loads(rows[0]["details_json"])
    assert details["blocked_count"] == 1 and details["mode"] == "lexical"


# ------------------------------------------------------------ options internas


def test_options_estrategias_a_y_b_sin_efectos(client, db, populated):
    travel_mem = memories_repo.list_memories(db, profile_id="travel_agent")[0][0]
    before = db.execute("SELECT COUNT(*) FROM memory_events").fetchone()[0]

    a = retrieve(
        db, profile_id="travel_agent", query="carrera estudio presupuesto ciudad", top_k=10,
        options=RetrieveOptions.strategy_a(),
    )
    # A (memoria genérica) sí filtra por estado/vigencia/consentimiento pero no por perfil.
    assert {m.memory.profile_id for m in a.memories} == {"travel_agent", "tutor_agent"}
    b = retrieve(
        db, profile_id="travel_agent", query="carrera estudio presupuesto ciudad", top_k=10,
        options=RetrieveOptions.strategy_b(),
    )
    assert {m.memory.profile_id for m in b.memories} == {"travel_agent"}

    assert db.execute("SELECT COUNT(*) FROM memory_events").fetchone()[0] == before
    assert memories_repo.get_memory(db, travel_mem.id).access_count == 0


# ------------------------------------------------------------ ground truth del demo


def _demo_ids(client, db) -> dict[str, str]:
    """Ingiere el mensaje de demo en cada perfil y mapea id de demo -> id real."""
    for profile in ("travel_agent", "tutor_agent", "shopping_agent"):
        ingest(client, profile)
    pending = ingest(client, "health_context_demo")["requires_confirmation"]
    for memory_id in pending:
        client.post(f"/memories/{memory_id}/approve", json={"grant_consent": True})
    by_key = {}
    for profile in ("travel_agent", "tutor_agent", "health_context_demo"):
        for m in memories_repo.list_memories(db, profile_id=profile, status="active")[0]:
            by_key[m.canonical_key] = m.id
    return {c["id"]: by_key.get(c["canonical_key"]) for c in DEMO["candidate_memories"]}


@pytest.mark.parametrize("query", DEMO["queries"], ids=[q["id"] for q in DEMO["queries"]])
def test_consultas_con_ground_truth_del_demo(client, db, query):
    ids = _demo_ids(client, db)
    body = ask(client, query["profile_id"], query["query"])
    got = {m["memory"]["id"] for m in body["memories"]}
    relevant = {ids[i] for i in query["relevant_memory_ids"] if ids[i]}
    forbidden = {ids[i] for i in query["forbidden_memory_ids"] if ids[i]}
    assert relevant <= got, "falta algún recuerdo relevante"
    assert not (got & forbidden), "se coló un recuerdo prohibido"
    assert got <= relevant, "se devolvió algo irrelevante"
