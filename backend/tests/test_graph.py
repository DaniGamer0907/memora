"""Grafo dinámico (Sprint 3): creación, refuerzo, decaimiento, activación, GET /graph y ciclo de vida."""

from __future__ import annotations

import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from memora.domain.ids import utcnow_iso
from memora.domain.models import format_utc_timestamp
from memora.graph import builder
from memora.graph.reinforcement import (
    DEFAULT_GRAPH_PARAMS,
    GraphParams,
    effective_weight,
    reinforced_weight,
)
from memora.repositories import events as events_repo
from memora.repositories import memories as memories_repo
from memora.repositories import relations as relations_repo
from memora.repositories.relations import CO_USED_WITH, RELATED_TO, SUPERSEDES
from memora.retrieval import service as retrieval

MESSAGE = (
    "Me mudé a Medellín, mi presupuesto de viaje es 2.000.000 COP, "
    "estudio Ingeniería de Sistemas y tengo alergia a la penicilina"
)
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
PAIR_QUERY = "viaje Medellín"  # ambos recuerdos del mensaje puntúan >= 0.5 (medido)


# ---------------------------------------------------------------- helpers


def _ingest(client: TestClient, profile_id: str, text: str = MESSAGE, **extra) -> dict:
    resp = client.post(
        "/memories/ingest", json={"profile_id": profile_id, "text": text, **extra}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _ask(client: TestClient, profile_id: str, query: str) -> dict:
    resp = client.post("/memories/retrieve", json={"profile_id": profile_id, "query": query})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _ids(body: dict) -> set[str]:
    return {item["memory"]["id"] for item in body["memories"]}


def _graph(client: TestClient, **params) -> dict:
    resp = client.get("/graph", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _mem(conn: sqlite3.Connection, content: str, **over) -> str:
    args = dict(
        profile_id="travel_agent",
        scope="profile",
        kind="semantic",
        category="travel_preferences",  # sin TTL: su recencia no depende de la fecha
        canonical_key=None,
        subject=None,
        predicate=None,
        value=None,
        content=content,
        importance=0.9,
        confidence=0.99,
        sensitivity="normal",
        consent_status="not_required",
        source="test",
        status="active",
        expires_at=None,
    )
    args.update(over)
    memory = memories_repo.insert_memory(conn, **args)
    conn.commit()
    return memory.id


def _edge(
    conn: sqlite3.Connection,
    source: str,
    target: str,
    relation_type: str = RELATED_TO,
    *,
    weight: float = 1.0,
    created_at: str | None = None,
) -> str:
    relation, _ = relations_repo.create_relation(
        conn, source, target, relation_type, weight=weight, now=created_at or utcnow_iso()
    )
    conn.commit()
    return relation.id


def _all_relations(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM memory_relations").fetchall()


def _db_bytes(db_path: Path) -> bytes:
    data = b""
    for suffix in ("", "-wal"):
        f = Path(str(db_path) + suffix)
        if f.exists():
            data += f.read_bytes()
    return data


def _retrieve(
    conn: sqlite3.Connection, query: str, options: retrieval.RetrieveOptions
) -> retrieval.RetrieveResponse:
    return retrieval.retrieve(conn, profile_id="travel_agent", query=query, options=options)


def _c_at(now: datetime = T0) -> retrieval.RetrieveOptions:
    """Estrategia C con `now` fijo, sin efectos secundarios (lectura pura)."""
    return retrieval.RetrieveOptions(now=now, record_effects=False, use_graph=True)


# ---------------------------------------------------------------- fórmulas (con `now` fijo)


def test_reinforcement_formula_stays_in_unit_interval():
    assert reinforced_weight(0.0, 0.2) == pytest.approx(0.2)
    assert reinforced_weight(0.2, 0.2) == pytest.approx(0.36)
    assert reinforced_weight(0.5, 0.2) == pytest.approx(0.6)
    assert reinforced_weight(0.999, 0.2) <= 1.0
    assert reinforced_weight(1.0, 0.2) == 1.0


def test_decay_formula_with_fixed_now():
    params = DEFAULT_GRAPH_PARAMS
    anchor = format_utc_timestamp(T0)
    later = T0 + timedelta(days=35)
    assert effective_weight(0.8, anchor, later, params) == pytest.approx(
        0.8 * math.exp(-params.decay_per_day * 35)
    )
    assert effective_weight(0.8, anchor, T0, params) == pytest.approx(0.8)
    # Un ancla futura (reloj desfasado) no sube el peso ni decae de más.
    assert effective_weight(0.8, format_utc_timestamp(later), T0, params) == pytest.approx(0.8)


def test_supersedes_never_decays(client: TestClient, conn: sqlite3.Connection):
    old = _mem(conn, "Presupuesto antiguo")
    new = _mem(conn, "Presupuesto nuevo")
    _edge(conn, new, old, SUPERSEDES, weight=1.0, created_at=format_utc_timestamp(T0))
    graph = builder.build_graph(
        conn, profile_id="travel_agent", include_inactive=True, now=T0 + timedelta(days=900)
    )
    edge = next(e for e in graph.edges if e.relation_type == SUPERSEDES)
    assert edge.weight == pytest.approx(1.0)


# ---------------------------------------------------------------- creación: related_to y supersedes


def test_demo_message_links_city_and_budget(client: TestClient, conn: sqlite3.Connection):
    body = _ingest(client, "travel_agent")
    assert len(body["stored_ids"]) == 2
    rows = _all_relations(conn)
    assert len(rows) == 1
    row = rows[0]
    assert row["relation_type"] == RELATED_TO
    assert {row["source_memory_id"], row["target_memory_id"]} == set(body["stored_ids"])
    assert row["weight"] == pytest.approx(DEFAULT_GRAPH_PARAMS.related_initial_weight)
    assert row["last_reinforced_at"] is None  # nace sin uso


def test_no_edge_to_denied_or_unstored_candidates(client: TestClient, conn: sqlite3.Connection):
    body = _ingest(client, "travel_agent")
    denied = [c for c in body["candidates"] if c["policy_decision"] == "deny"]
    assert denied, "el mensaje de la demo debe traer candidatos denegados"
    stored = set(body["stored_ids"])
    for row in _all_relations(conn):
        assert {row["source_memory_id"], row["target_memory_id"]} <= stored


def test_single_memory_message_creates_no_edge(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent", "Vivo en Medellín")
    assert _all_relations(conn) == []


def test_repeated_ingest_does_not_duplicate_related(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    _ingest(client, "travel_agent")
    assert len([r for r in _all_relations(conn) if r["relation_type"] == RELATED_TO]) == 1


def test_supersedes_created_on_approval(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent", "mi presupuesto de viaje es 2.000.000 COP")
    pending = _ingest(
        client, "travel_agent", "mi presupuesto de viaje es 3.000.000 COP", require_approval=True
    )["requires_confirmation"][0]
    listing = client.get("/memories", params={"profile_id": "travel_agent", "status": "active"})
    old = listing.json()["items"][0]["id"]
    assert client.post(f"/memories/{pending}/approve").status_code == 200
    rel = [r for r in _all_relations(conn) if r["relation_type"] == SUPERSEDES]
    assert len(rel) == 1
    assert (rel[0]["source_memory_id"], rel[0]["target_memory_id"]) == (pending, old)
    assert rel[0]["weight"] == pytest.approx(1.0)


def test_symmetric_pair_is_stored_once_in_either_order(client: TestClient, conn: sqlite3.Connection):
    a = _mem(conn, "Uno")
    b = _mem(conn, "Dos")
    _, first = relations_repo.create_relation(conn, a, b, RELATED_TO, weight=0.2, now=utcnow_iso())
    _, second = relations_repo.create_relation(conn, b, a, RELATED_TO, weight=0.2, now=utcnow_iso())
    assert first is True and second is False
    assert len(_all_relations(conn)) == 1
    assert relations_repo.get_relation(conn, a, b, RELATED_TO) == relations_repo.get_relation(
        conn, b, a, RELATED_TO
    )


def test_directed_supersedes_keeps_both_directions(client: TestClient, conn: sqlite3.Connection):
    a = _mem(conn, "Uno")
    b = _mem(conn, "Dos")
    _, first = relations_repo.create_relation(conn, a, b, SUPERSEDES, weight=1.0, now=utcnow_iso())
    _, second = relations_repo.create_relation(conn, b, a, SUPERSEDES, weight=1.0, now=utcnow_iso())
    assert first and second
    assert len(_all_relations(conn)) == 2


def test_trigger_rejects_noncanonical_symmetric_insert(client: TestClient, conn: sqlite3.Connection):
    a = _mem(conn, "Uno")
    b = _mem(conn, "Dos")
    high, low = max(a, b), min(a, b)
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute(
            "INSERT INTO memory_relations (id, source_memory_id, target_memory_id, relation_type, "
            "weight, created_at) VALUES ('rel_x', ?, ?, 'related_to', 0.2, ?)",
            (high, low, utcnow_iso()),
        )
    conn.rollback()


def test_relation_events_carry_only_ids_and_weights(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    _ask(client, "travel_agent", PAIR_QUERY)
    events, _ = events_repo.list_events(conn, event_type="relation_created")
    events += events_repo.list_events(conn, event_type="relation_reinforced")[0]
    assert events
    for event in events:
        assert set(event.details) <= {"relation_type", "weight_before", "weight_after"}
        assert len(event.memory_ids) == 2
    assert "Medell" not in str([e.details for e in events])


# ---------------------------------------------------------------- refuerzo por co-uso


def test_joint_retrieval_reinforces_co_used_with(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    body = _ask(client, "travel_agent", PAIR_QUERY)
    assert len(body["memories"]) == 2
    co = [r for r in _all_relations(conn) if r["relation_type"] == CO_USED_WITH]
    assert len(co) == 1
    assert co[0]["last_reinforced_at"] is not None
    assert co[0]["weight"] == pytest.approx(DEFAULT_GRAPH_PARAMS.learning_rate)


def test_reinforcement_follows_update_rule_on_repeat(conn: sqlite3.Connection, client: TestClient):
    _ingest(client, "travel_agent")
    options = retrieval.RetrieveOptions(now=T0)
    _retrieve(conn, PAIR_QUERY, options)
    _retrieve(conn, PAIR_QUERY, options)
    conn.commit()
    co = [r for r in _all_relations(conn) if r["relation_type"] == CO_USED_WITH]
    assert co[0]["weight"] == pytest.approx(reinforced_weight(0.2, 0.2))  # 0.36


def test_listing_never_reinforces(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    for _ in range(3):
        assert client.get("/memories", params={"profile_id": "travel_agent"}).status_code == 200
    assert not [r for r in _all_relations(conn) if r["relation_type"] == CO_USED_WITH]


def test_record_effects_false_does_not_mutate_graph(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    before_rels = [tuple(r) for r in _all_relations(conn)]
    _, before_events = events_repo.list_events(conn)
    _retrieve(conn, PAIR_QUERY, retrieval.RetrieveOptions.strategy_c())
    _retrieve(conn, PAIR_QUERY, retrieval.RetrieveOptions.strategy_b())
    conn.commit()
    assert [tuple(r) for r in _all_relations(conn)] == before_rels
    assert events_repo.list_events(conn)[1] == before_events


def test_co_use_below_threshold_is_not_reinforced(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    strict = GraphParams(co_use_min_score=0.99)
    _retrieve(conn, PAIR_QUERY, retrieval.RetrieveOptions(now=T0, graph_params=strict))
    conn.commit()
    assert not [r for r in _all_relations(conn) if r["relation_type"] == CO_USED_WITH]


def test_concurrent_reinforcements_do_not_duplicate_or_500(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    with ThreadPoolExecutor(8) as pool:
        codes = list(
            pool.map(lambda _: client.post(
                "/memories/retrieve", json={"profile_id": "travel_agent", "query": PAIR_QUERY}
            ).status_code, range(8))
        )
    assert codes == [200] * 8
    co = [r for r in _all_relations(conn) if r["relation_type"] == CO_USED_WITH]
    assert len(co) == 1
    # 8 refuerzos seguidos con lr=0.2: 1 - 0.8^8 (el decaimiento entre ellos es despreciable).
    assert co[0]["weight"] == pytest.approx(1 - 0.8**8, rel=1e-3)


# ---------------------------------------------------------------- decaimiento al leer


def test_decay_applied_on_read_in_graph_view(client: TestClient, conn: sqlite3.Connection):
    a = _mem(conn, "Uno")
    b = _mem(conn, "Dos")
    _edge(conn, a, b, CO_USED_WITH, weight=0.8, created_at=format_utc_timestamp(T0))
    graph = builder.build_graph(conn, profile_id="travel_agent", now=T0 + timedelta(days=35))
    assert graph.edges[0].weight == pytest.approx(0.8 * math.exp(-0.02 * 35), abs=1e-4)
    later = T0 + timedelta(days=35)
    assert builder.build_graph(conn, profile_id="travel_agent", min_weight=0.5, now=later).edges == []


# ---------------------------------------------------------------- GET /graph


def test_graph_by_profile_has_no_other_profile_nodes_or_edges(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    tutor = _ingest(client, "tutor_agent", "Estudio Ingeniería de Sistemas")["stored_ids"][0]
    graph = _graph(client, profile_id="travel_agent")
    assert graph["nodes"] and all(n["profile_id"] == "travel_agent" for n in graph["nodes"])
    node_ids = {n["id"] for n in graph["nodes"]}
    assert tutor not in node_ids
    for edge in graph["edges"]:
        assert edge["source"] in node_ids and edge["target"] in node_ids
    assert tutor not in str(graph)


def test_graph_global_returns_every_profile(client: TestClient):
    _ingest(client, "travel_agent")
    _ingest(client, "tutor_agent", "Estudio Ingeniería de Sistemas")
    profiles = {n["profile_id"] for n in _graph(client)["nodes"]}
    assert profiles == {"travel_agent", "tutor_agent"}


def test_graph_hides_inactive_unless_requested(client: TestClient, conn: sqlite3.Connection):
    body = _ingest(client, "travel_agent")
    archived = body["stored_ids"][1]
    client.post(f"/memories/{archived}/archive")
    default = _graph(client, profile_id="travel_agent")
    assert archived not in {n["id"] for n in default["nodes"]}
    assert all(archived not in (e["source"], e["target"]) for e in default["edges"])
    full = _graph(client, profile_id="travel_agent", include_inactive="true")
    node = next(n for n in full["nodes"] if n["id"] == archived)
    assert node["status"] == "archived"
    assert any(archived in (e["source"], e["target"]) for e in full["edges"])


def test_pending_sensitive_label_hides_content(client: TestClient):
    body = _ingest(client, "health_context_demo", "tengo alergia a la penicilina")
    pending = body["requires_confirmation"][0]
    graph = _graph(client, profile_id="health_context_demo", include_inactive="true")
    node = next(n for n in graph["nodes"] if n["id"] == pending)
    assert node["status"] == "pending"
    assert node["label"] == builder.PENDING_SENSITIVE_LABEL
    assert "penicilina" not in str(graph).lower()


def test_graph_node_size_field_is_importance_not_access_count(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    for node in _graph(client, profile_id="travel_agent")["nodes"]:
        assert 0 <= node["importance"] <= 1
        assert "access_count" in node  # dato adicional, no factor de tamaño


def test_deleted_memory_disappears_with_its_edges(
    client: TestClient, conn: sqlite3.Connection, db_path: Path
):
    body = _ingest(client, "travel_agent")
    destination, budget = body["stored_ids"]
    relation_id = _all_relations(conn)[0]["id"]
    assert client.delete(f"/memories/{destination}").status_code == 200
    assert all(r["id"] != relation_id for r in _all_relations(conn))
    graph = _graph(client, profile_id="travel_agent")
    assert destination not in {n["id"] for n in graph["nodes"]}
    assert graph["edges"] == []
    assert budget in {n["id"] for n in graph["nodes"]}
    assert relation_id.encode() not in _db_bytes(db_path)


# ---------------------------------------------------------------- activación de grafo (C)


def _seed_and_neighbor(
    conn: sqlite3.Connection, neighbor_text: str = "Prefiere viajar en tren.", **over
) -> tuple[str, str]:
    seed = _mem(conn, "Le gusta el clima de Medellín.")
    neighbor = _mem(conn, neighbor_text, **over)
    _edge(conn, seed, neighbor, RELATED_TO, weight=1.0)
    return seed, neighbor


def test_graph_neighbor_enters_and_reason_says_so(client: TestClient, conn: sqlite3.Connection):
    seed, neighbor = _seed_and_neighbor(conn)
    result = _retrieve(conn, "Medellín", _c_at())
    by_id = {m.memory.id: m for m in result.memories}
    assert seed in by_id and neighbor in by_id
    item = by_id[neighbor]
    assert item.score_components.graph_activation == pytest.approx(1.0)
    assert "grafo" in item.reason
    assert "Prefiere viajar" not in item.reason  # el motivo no repite contenido ajeno a la consulta


def test_strategy_b_ignores_graph(client: TestClient, conn: sqlite3.Connection):
    seed, neighbor = _seed_and_neighbor(conn)
    result = _retrieve(conn, "Medellín", retrieval.RetrieveOptions.strategy_b())
    assert neighbor not in {m.memory.id for m in result.memories}
    assert all(m.score_components.graph_activation == 0 for m in result.memories)


@pytest.mark.parametrize(
    "neighbor_over",
    [
        pytest.param({"status": "pending"}, id="pendiente"),
        pytest.param({"status": "archived"}, id="archivado"),
        pytest.param({"status": "expired"}, id="expirado-estado"),
        pytest.param({"status": "superseded"}, id="sustituido"),
        pytest.param({"expires_at": "2000-01-01T00:00:00Z"}, id="expirado-por-fecha"),
        pytest.param(
            {"category": "accessibility_needs", "sensitivity": "sensitive", "consent_status": "pending"},
            id="sin-consentimiento",
        ),
        pytest.param({"category": "academic_progress"}, id="categoria-denegada"),
        pytest.param({"profile_id": "tutor_agent", "category": "study_goals"}, id="otro-perfil"),
    ],
)
def test_graph_never_admits_what_hard_filters_exclude(
    client: TestClient, conn: sqlite3.Connection, neighbor_over
):
    seed, neighbor = _seed_and_neighbor(conn, **neighbor_over)
    # Una arista fuerte (1.0) y metadatos altos: si se admitiera, pasaría el umbral.
    result = _retrieve(conn, "Medellín", _c_at())
    ids = {m.memory.id for m in result.memories}
    assert seed in ids
    assert neighbor not in ids
    assert "Prefiere viajar" not in (result.context_text or "")


def test_admissible_neighbor_control_is_admitted(client: TestClient, conn: sqlite3.Connection):
    """Control del test anterior: el mismo montaje con un vecino válido sí entra."""
    seed, neighbor = _seed_and_neighbor(conn)
    result = _retrieve(conn, "Medellín", _c_at())
    assert neighbor in {m.memory.id for m in result.memories}


def test_strategy_c_finds_neighbor_that_b_misses_real_demo(client: TestClient, conn: sqlite3.Connection):
    """Caso real (no construido): el mensaje de la demo, consulta «Medellín».
    B devuelve solo el destino; C añade el presupuesto por su related_to."""
    body = _ingest(client, "travel_agent")
    destination, budget = body["stored_ids"]
    b_result = _retrieve(conn, "Medellín", retrieval.RetrieveOptions.strategy_b())
    b_ids = {m.memory.id for m in b_result.memories}
    c_result = _retrieve(conn, "Medellín", retrieval.RetrieveOptions.strategy_c())
    c_ids = {m.memory.id for m in c_result.memories}
    assert b_ids == {destination}
    assert c_ids == {destination, budget}
    budget_item = next(m for m in c_result.memories if m.memory.id == budget)
    assert "grafo" in budget_item.reason


def test_api_retrieve_uses_graph(client: TestClient):
    body = _ingest(client, "travel_agent")
    assert set(body["stored_ids"]) <= _ids(_ask(client, "travel_agent", "Medellín"))


def test_graph_activation_follows_current_weight(client: TestClient, conn: sqlite3.Connection):
    """El peso que activa es el EFECTIVO: con el tiempo, un vecino deja de entrar."""
    seed, neighbor = _seed_and_neighbor(conn)
    conn.execute("UPDATE memory_relations SET weight = 0.2, created_at = ?", (format_utc_timestamp(T0),))
    conn.commit()
    near = _retrieve(conn, "Medellín", _c_at())
    assert neighbor in {m.memory.id for m in near.memories}
    far = _retrieve(
        conn, "Medellín", _c_at(T0 + timedelta(days=365))
    )
    assert neighbor not in {m.memory.id for m in far.memories}


def test_archived_or_expired_memories_stop_activating_neighbors(client: TestClient, conn: sqlite3.Connection):
    seed, neighbor = _seed_and_neighbor(conn)
    options = _c_at()
    assert neighbor in {m.memory.id for m in _retrieve(conn, "Medellín", options).memories}
    client.post(f"/memories/{seed}/archive")
    assert neighbor not in {m.memory.id for m in _retrieve(conn, "Medellín", options).memories}
    conn.execute("UPDATE memories SET status = 'expired' WHERE id = ?", (seed,))
    conn.commit()
    assert neighbor not in {m.memory.id for m in _retrieve(conn, "Medellín", options).memories}


def test_archived_neighbor_is_not_returned_after_archiving_budget(
    client: TestClient, conn: sqlite3.Connection
):
    body = _ingest(client, "travel_agent")
    destination, budget = body["stored_ids"]
    client.post(f"/memories/{budget}/archive")
    ids = _ids(_ask(client, "travel_agent", "Medellín"))
    assert budget not in ids and destination in ids


# ---------------------------------------------------------------- supersedes y graph en la API


def test_supersedes_shows_in_graph_only_with_inactive(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent", "mi presupuesto de viaje es 2.000.000 COP")
    pending = _ingest(
        client, "travel_agent", "mi presupuesto de viaje es 3.000.000 COP", require_approval=True
    )["requires_confirmation"][0]
    client.post(f"/memories/{pending}/approve")
    default = _graph(client, profile_id="travel_agent")
    assert not [e for e in default["edges"] if e["relation_type"] == SUPERSEDES]
    full = _graph(client, profile_id="travel_agent", include_inactive="true")
    assert [e for e in full["edges"] if e["relation_type"] == SUPERSEDES]


def test_min_weight_filters_edges(client: TestClient, conn: sqlite3.Connection):
    _ingest(client, "travel_agent")
    assert _graph(client, profile_id="travel_agent", min_weight=0.5)["edges"] == []
    assert _graph(client, profile_id="travel_agent", min_weight=0.1)["edges"]


# ---------------------------------------------------------------- esquema


def test_schema_version_and_trigger_present(client: TestClient, conn: sqlite3.Connection):
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    assert "memory_relations_canonical_ai" in names


def test_builder_module_is_importable_and_labels_truncate(client: TestClient, conn: sqlite3.Connection):
    long_text = "Frase " * 40
    mid = _mem(conn, long_text)
    _mem(conn, "Otro recuerdo")
    graph = builder.build_graph(conn, profile_id="travel_agent")
    node = next(n for n in graph.nodes if n.id == mid)
    assert len(node.label) <= builder.LABEL_MAX_CHARS
    assert node.label.endswith("…")
