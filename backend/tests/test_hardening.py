"""Endurecimiento (informe de seguridad): Host, carreras, privacidad, límites, borrado físico."""

from __future__ import annotations

import json
import sqlite3
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from memora.config import Settings
from memora.db.connection import get_conn, init_db
from memora.domain.enums import PolicyDecision
from memora.domain.models import IngestRequest, ProfilePolicy
from memora.main import create_app
from memora.policy.engine import evaluate_candidate
from memora.repositories import memories as memories_repo
from memora.repositories import profiles as profiles_repo

from conftest import insert_profile

ROOT = Path(__file__).resolve().parents[2]
N = 8
JSON_HEADERS = {"content-type": "application/json"}


def _ingest(client: TestClient, profile: str, text: str, **extra):
    return client.post("/memories/ingest", json={"profile_id": profile, "text": text, **extra})


def _mem(conn: sqlite3.Connection, **over):
    args = dict(
        profile_id="travel_agent",
        scope="profile",
        kind="semantic",
        category="destination",
        canonical_key="travel.destination",
        subject=None,
        predicate=None,
        value="Medellín",
        content="Vive en Medellín",
        importance=0.7,
        confidence=0.9,
        sensitivity="normal",
        consent_status="not_required",
        source="test",
        status="active",
        expires_at=None,
    )
    args.update(over)
    return memories_repo.insert_memory(conn, **args)


# ---------------------------------------------------------------- A1 / B1 / B7


def test_a1_foreign_host_rejected(client: TestClient):
    assert client.get("/memories", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/health", headers={"Host": "localhost:8765"}).status_code == 200


def test_b1_cors_headers_limited(client: TestClient):
    base = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"}
    bad = client.options(
        "/memories/ingest", headers={**base, "Access-Control-Request-Headers": "x-evil"}
    )
    assert bad.status_code == 400
    ok = client.options(
        "/memories/ingest", headers={**base, "Access-Control-Request-Headers": "content-type"}
    )
    assert ok.status_code == 200


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.5", ""])
def test_b7_non_loopback_host_fails_at_startup(host: str):
    with pytest.raises(ValidationError, match="loopback"):
        Settings(_env_file=None, memora_host=host)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_b7_loopback_hosts_accepted(host: str):
    assert Settings(_env_file=None, memora_host=host).memora_host == host


# ---------------------------------------------------------------- A2


def test_a2_unique_index_rejects_duplicate_active(conn: sqlite3.Connection):
    insert_profile(conn, "travel_agent")
    _mem(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _mem(conn)
    _mem(conn, status="pending")  # activo + pendiente de la misma clave conviven
    with pytest.raises(sqlite3.IntegrityError):
        _mem(conn, status="pending")
    _mem(conn, status="archived")
    _mem(conn, status="archived")


def test_a2_migration_dedupes_existing_db(db_path: Path):
    init_db(db_path)
    conn = get_conn(db_path)
    conn.execute("DROP INDEX idx_memories_unique_vigente")
    insert_profile(conn, "travel_agent")
    first, second = _mem(conn), _mem(conn)
    conn.commit()
    conn.close()
    init_db(db_path)  # migra una BD preexistente con duplicados
    init_db(db_path)  # e idempotente
    conn = get_conn(db_path)
    rows = dict(conn.execute("SELECT id, status FROM memories").fetchall())
    conn.close()
    assert rows[second.id] == "active" and rows[first.id] == "archived"


@pytest.fixture
def slow_reads(monkeypatch: pytest.MonkeyPatch):
    """Ensancha la ventana leer->escribir: sin transacción de escritura la carrera se produce."""

    def slow(fn):
        def wrapper(*args, **kwargs):
            result = fn(*args, **kwargs)
            time.sleep(0.05)
            return result

        return wrapper

    for name in ("find_by_canonical_key", "get_memory"):
        monkeypatch.setattr(memories_repo, name, slow(getattr(memories_repo, name)))


def test_a2_concurrent_ingests_leave_one_active(client: TestClient, slow_reads):
    with ThreadPoolExecutor(N) as pool:
        codes = list(
            pool.map(
                lambda _: _ingest(client, "travel_agent", "Vivo en Medellín").status_code,
                range(N),
            )
        )
    assert codes == [200] * N
    items = client.get("/memories", params={"profile_id": "travel_agent", "status": "active"})
    assert len(items.json()["items"]) == 1


def test_a2_concurrent_approves_one_wins(client: TestClient, slow_reads):
    body = _ingest(client, "health_context_demo", "tengo alergia a la penicilina").json()
    mem_id = body["requires_confirmation"][0]
    with ThreadPoolExecutor(N) as pool:
        codes = list(
            pool.map(
                lambda _: client.post(
                    f"/memories/{mem_id}/approve", json={"grant_consent": True}
                ).status_code,
                range(N),
            )
        )
    assert sorted(codes) == [200] + [409] * (N - 1)
    events = client.get("/events", params={"memory_id": mem_id, "event_type": "memory_approved"})
    assert events.json()["total"] == 1


def test_a2_pending_with_same_key_as_active_still_works(client: TestClient):
    """Flujo activo + nuevo valor que requiere aprobación: el pendiente convive y luego sustituye."""
    _ingest(client, "travel_agent", "mi presupuesto de viaje es 2.000.000 COP")
    for _ in range(2):  # repetirlo no crea un segundo pendiente
        _ingest(
            client,
            "travel_agent",
            "mi presupuesto de viaje es 3.000.000 COP",
            require_approval=True,
        )
    pending = client.get("/memories", params={"profile_id": "travel_agent", "status": "pending"})
    assert len(pending.json()["items"]) == 1
    assert client.post(f"/memories/{pending.json()['items'][0]['id']}/approve").status_code == 200
    active = client.get("/memories", params={"profile_id": "travel_agent", "status": "active"})
    assert [m["value"] for m in active.json()["items"]] == ["3000000 COP"]


def test_a2_ingest_activating_pending_supersedes_active(client: TestClient):
    _ingest(client, "travel_agent", "mi presupuesto de viaje es 2.000.000 COP")
    _ingest(
        client, "travel_agent", "mi presupuesto de viaje es 3.000.000 COP", require_approval=True
    )
    resp = _ingest(client, "travel_agent", "mi presupuesto de viaje es 4.000.000 COP")
    assert resp.status_code == 200
    active = client.get("/memories", params={"profile_id": "travel_agent", "status": "active"})
    assert [m["value"] for m in active.json()["items"]] == ["4000000 COP"]


# ---------------------------------------------------------------- M1


def test_m1_denied_candidates_do_not_echo_content(client: TestClient):
    cands = _ingest(client, "travel_agent", "tengo alergia a la penicilina").json()["candidates"]
    denied = [c for c in cands if c["policy_decision"] == "deny"]
    assert denied
    for c in denied:
        assert c["content"] is None and c["value"] is None and c["canonical_key"] is None
        assert c["category"] and c["reason"]
        assert "penicilina" not in json.dumps(c).lower()


def test_m1_consent_candidates_keep_content(client: TestClient):
    body = _ingest(client, "health_context_demo", "tengo alergia a la penicilina").json()
    pending = [c for c in body["candidates"] if c["policy_decision"] == "require_consent"]
    assert pending and "penicilina" in pending[0]["content"].lower()


# ---------------------------------------------------------------- M3


def test_m3_offset_and_limit_bounded(client: TestClient):
    for path in ("/memories", "/events"):
        assert client.get(path, params={"offset": 99999999999999999999}).status_code == 422
        assert client.get(path, params={"limit": 10**9}).status_code == 422


@pytest.mark.parametrize("days", [10**12, -5, 0, 3651])
def test_m3_retention_days_out_of_range_rejected(client: TestClient, days: int):
    policy = {"allow_categories": ["destination"], "retention_days": {"destination": days}}
    assert client.post("/profiles", json={"name": "Raro", "policy": policy}).status_code == 422
    assert client.patch("/profiles/travel_agent", json={"policy": policy}).status_code == 422


def test_m3_retention_days_null_and_in_range_accepted(client: TestClient):
    policy = {"allow_categories": ["destination"], "retention_days": {"destination": 3650, "x": None}}
    assert client.post("/profiles", json={"name": "Ok", "policy": policy}).status_code == 201


def test_m3_stored_out_of_range_profile_does_not_break_ingest(client: TestClient, db_path: Path):
    conn = get_conn(db_path)
    policy = ProfilePolicy(allow_categories=["destination"]).model_dump()
    policy["retention_days"] = {"destination": 10**12}
    conn.execute(
        "UPDATE agent_profiles SET policy_json = ? WHERE id = 'travel_agent'", (json.dumps(policy),)
    )
    conn.commit()
    conn.close()
    assert _ingest(client, "travel_agent", "Vivo en Medellín").status_code == 200


def test_m3_unhandled_error_is_generic(settings: Settings, monkeypatch: pytest.MonkeyPatch):
    from memora.api.routers import memories as router

    def boom(*_a, **_k):
        raise RuntimeError("secreto-del-usuario")

    monkeypatch.setattr(router.ingestion, "ingest", boom)
    with TestClient(create_app(settings), base_url="http://127.0.0.1", raise_server_exceptions=False) as c:
        resp = _ingest(c, "travel_agent", "hola")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Error interno"}


# ---------------------------------------------------------------- M4


def test_m4_size_limits(client: TestClient):
    assert _ingest(client, "travel_agent", "a" * 8001).status_code == 422
    assert _ingest(client, "travel_agent", "Vivo", source="x" * 41).status_code == 422
    assert _ingest(client, "travel_agent", "Vivo", source="evil source!").status_code == 422
    q = client.post("/memories/retrieve", json={"profile_id": "travel_agent", "query": "a" * 8001})
    assert q.status_code == 422
    big = {"allow_categories": ["destination"] * 65}
    assert client.post("/profiles", json={"name": "P", "policy": big}).status_code == 422
    bad = {"allow_categories": ["Mala Categoria"]}
    assert client.post("/profiles", json={"name": "P", "policy": bad}).status_code == 422
    long_desc = {"name": "P", "description": "d" * 501, "policy": {}}
    assert client.post("/profiles", json=long_desc).status_code == 422


def test_m4_edit_and_archive_limits(client: TestClient):
    mid = _ingest(client, "travel_agent", "Vivo en Medellín").json()["stored_ids"][0]
    assert client.patch(f"/memories/{mid}", json={"content": "c" * 2001}).status_code == 422
    long_reason = {"change_reason": "r" * 501, "importance": 0.5}
    assert client.patch(f"/memories/{mid}", json=long_reason).status_code == 422
    assert client.post(f"/memories/{mid}/archive", json={"reason": "r" * 501}).status_code == 422


def test_m4_examples_remain_valid():
    profiles = json.loads((ROOT / "examples" / "agent_profiles.json").read_text(encoding="utf-8"))
    for p in profiles:
        ProfilePolicy.model_validate(p["policy"])
        assert len(p["description"]) <= 500
    dataset = json.loads((ROOT / "examples" / "demo_dataset.json").read_text(encoding="utf-8"))
    IngestRequest(profile_id="travel_agent", text=dataset["ingest_message"])


# ---------------------------------------------------------------- M5


def _forms(text: str) -> list[bytes]:
    """Original, minúsculas y minúsculas sin tildes: el índice FTS guarda la forma plegada."""
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c)
    )
    return [text.encode(), text.lower().encode(), folded.encode()]


def test_m5_delete_leaves_no_trace_in_files(client: TestClient, db_path: Path):
    secret = "zanahoriaSecretaÑandúXyz"
    resp = _ingest(client, "travel_agent", f"mi presupuesto de viaje es 9.000.000 COP {secret}")
    mid = resp.json()["stored_ids"][0]
    edit = client.patch(f"/memories/{mid}", json={"content": f"nota {secret} privada"})
    assert edit.status_code == 200
    assert client.delete(f"/memories/{mid}").status_code == 200
    for suffix in ("", "-wal"):
        f = Path(str(db_path) + suffix)
        if f.exists():
            data = f.read_bytes()
            for form in _forms(secret):
                assert form not in data, (f.name, form)


# ---------------------------------------------------------------- B4


def test_b4_base_sensitive_list_cannot_be_unlisted():
    policy = ProfilePolicy(
        allow_categories=["disability", "financial_account", "destination"],
        sensitive_categories_require_consent=[],
    )
    for category in ("disability", "financial_account"):
        out = evaluate_candidate(policy, category=category)
        assert out.decision == PolicyDecision.REQUIRE_CONSENT
    assert evaluate_candidate(policy, category="destination").decision == PolicyDecision.ALLOW


# ---------------------------------------------------------------- segundo endurecimiento: helpers

BUDGET_2M = "Mi presupuesto de viaje es 2.000.000 COP"
BUDGET_3M = "Mi presupuesto de viaje es 3.000.000 COP"
BUDGET_4M = "Mi presupuesto de viaje es 4.000.000 COP"
SHARED_POLICY = {"allow_categories": ["destination"], "allow_shared_scope": True}


def _budget(client: TestClient, text: str = BUDGET_2M) -> str:
    return _ingest(client, "travel_agent", text).json()["stored_ids"][0]


def _pending(client: TestClient, text: str, profile: str = "travel_agent") -> str:
    return _ingest(client, profile, text, require_approval=True).json()["requires_confirmation"][0]


def _items(client: TestClient, profile_id: str, status: str) -> list[dict]:
    params = {"profile_id": profile_id, "status": status}
    return client.get("/memories", params=params).json()["items"]


def _ask(client: TestClient, profile_id: str, query: str) -> dict:
    return client.post("/memories/retrieve", json={"profile_id": profile_id, "query": query}).json()


def _iso(days: float) -> str:
    moment = datetime.now(timezone.utc) + timedelta(days=days)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _set_policy(client: TestClient, profile_id: str, **changes) -> None:
    policy = next(p for p in client.get("/profiles").json() if p["id"] == profile_id)["policy"]
    policy.update(changes)
    resp = client.patch(f"/profiles/{profile_id}", json={"policy": policy})
    assert resp.status_code == 200, resp.text


def _shared_pair(client: TestClient) -> None:
    for name in ("Owner Shared", "Viewer Shared"):
        resp = client.post("/profiles", json={"name": name, "policy": SHARED_POLICY})
        assert resp.status_code == 201


def _db_bytes(db_path: Path) -> bytes:
    data = b""
    for suffix in ("", "-wal"):
        f = Path(str(db_path) + suffix)
        if f.exists():
            data += f.read_bytes()
    return data


# ---------------------------------------------------------------- A-1: borrado y sustitución


def test_a1_superseded_value_is_gone_after_delete(client: TestClient, db_path: Path):
    first = _budget(client, BUDGET_2M)
    current = _pending(client, BUDGET_3M)
    assert client.post(f"/memories/{current}/approve").status_code == 200
    # Mientras el sustituido existe, el historial del nuevo muestra el valor anterior.
    versions = client.get(f"/memories/{current}/versions").json()["versions"]
    assert [v["previous_value"] for v in versions] == ["2000000 COP"]
    assert client.delete(f"/memories/{first}").status_code == 200
    assert client.get(f"/memories/{current}/versions").json()["versions"] == []
    data = _db_bytes(db_path)
    assert b"2000000" not in data and b"2.000.000" not in data


def test_a1_normal_budget_change_still_records_previous_value(client: TestClient):
    mid = _budget(client, BUDGET_2M)
    _ingest(client, "travel_agent", BUDGET_3M)  # allow: mismo registro, valor vigente nuevo
    versions = client.get(f"/memories/{mid}/versions").json()["versions"]
    assert [(v["previous_value"], v["new_value"]) for v in versions] == [
        ("2000000 COP", "3000000 COP")
    ]


def test_a1_migration_links_legacy_copies_or_drops_orphans(db_path: Path):
    init_db(db_path)
    conn = get_conn(db_path)
    insert_profile(conn, "travel_agent")
    origin = _mem(conn, value="Medellín", content="Vive en Medellín", status="superseded")
    current = _mem(conn, value="Cali", content="Vive en Cali", status="active")
    legacy = "Sustituye al recuerdo activo anterior al aprobarse"
    for vid, previous in (("ver_link", "Medellín"), ("ver_orphan", "Bogotá")):
        conn.execute(
            "INSERT INTO memory_versions (id, memory_id, previous_value_json, new_value_json, "
            "change_reason, source, created_at) VALUES (?, ?, ?, ?, ?, 'approval', ?)",
            (
                vid,
                current.id,
                json.dumps(previous, ensure_ascii=False),  # mismo formato que el repositorio
                json.dumps("Cali", ensure_ascii=False),
                legacy,
                "2026-01-01T00:00:00Z",
            ),
        )
    conn.commit()
    conn.close()
    init_db(db_path)  # migra las copias antiguas
    conn = get_conn(db_path)
    rows = conn.execute(
        "SELECT id, source_memory_id FROM memory_versions WHERE memory_id = ?", (current.id,)
    ).fetchall()
    conn.close()
    assert [(r["id"], r["source_memory_id"]) for r in rows] == [("ver_link", origin.id)]


# ---------------------------------------------------------------- A-2: vigencia en PATCH


@pytest.mark.parametrize(
    "value", ["zzz", "", "2030-01-01T00:00:00", "2030-01-01T00:00:00+02:00", "2030-13-01T00:00:00Z"]
)
def test_a2_expires_at_must_be_iso_utc(client: TestClient, value: str):
    mid = _budget(client)
    assert client.patch(f"/memories/{mid}", json={"expires_at": value}).status_code == 422


def test_a2_expires_at_cannot_exceed_policy_ttl(client: TestClient):
    mid = _budget(client)  # travel_budget: 90 días
    assert client.patch(f"/memories/{mid}", json={"expires_at": _iso(120)}).status_code == 403
    resp = client.patch(f"/memories/{mid}", json={"expires_at": _iso(30)})
    assert resp.status_code == 200
    assert resp.json()["expires_at"].endswith("Z")


def test_a2_shortening_is_allowed_and_past_is_rejected(client: TestClient):
    mid = _budget(client)
    assert client.patch(f"/memories/{mid}", json={"expires_at": _iso(-1)}).status_code == 422
    assert client.patch(f"/memories/{mid}", json={"expires_at": _iso(1)}).status_code == 200


def test_a2_expired_memory_cannot_be_reopened(client: TestClient, db_path: Path):
    mid = _budget(client)
    conn = get_conn(db_path)
    conn.execute("UPDATE memories SET expires_at = '2020-01-01T00:00:00.000Z' WHERE id = ?", (mid,))
    conn.commit()
    conn.close()
    assert client.patch(f"/memories/{mid}", json={"expires_at": _iso(30)}).status_code == 403
    found = [r["memory"]["id"] for r in _ask(client, "travel_agent", "presupuesto")["memories"]]
    assert mid not in found


# ---------------------------------------------------------------- M-1 / M-4: compartidos


def test_m1_foreign_pending_shared_is_not_counted(client: TestClient):
    _shared_pair(client)
    pid = _pending(client, "Vivo en Medellín", profile="owner_shared")
    assert client.patch(f"/memories/{pid}", json={"scope": "shared"}).status_code == 200
    seen = _ask(client, "viewer_shared", "Medellín")
    assert seen["memories"] == [] and seen["exclusions"] == [] and seen["blocked_count"] == 0
    assert client.post(f"/memories/{pid}/approve").status_code == 200
    assert [r["memory"]["id"] for r in _ask(client, "viewer_shared", "Medellín")["memories"]] == [pid]


def test_m1_foreign_archived_shared_is_not_counted(client: TestClient):
    _shared_pair(client)
    pid = _pending(client, "Vivo en Medellín", profile="owner_shared")
    client.patch(f"/memories/{pid}", json={"scope": "shared"})
    client.post(f"/memories/{pid}/approve")
    client.post(f"/memories/{pid}/archive")
    seen = _ask(client, "viewer_shared", "Medellín")
    assert seen["memories"] == [] and seen["exclusions"] == []


def test_m4_owner_revoking_shared_makes_memory_private(client: TestClient):
    _shared_pair(client)
    pid = _pending(client, "Vivo en Medellín", profile="owner_shared")
    client.patch(f"/memories/{pid}", json={"scope": "shared"})
    client.post(f"/memories/{pid}/approve")
    assert len(_ask(client, "viewer_shared", "Medellín")["memories"]) == 1
    _set_policy(client, "owner_shared", allow_shared_scope=False)
    seen = _ask(client, "viewer_shared", "Medellín")
    assert seen["memories"] == [] and seen["exclusions"] == []


def test_m4_consent_is_revalidated_with_current_policy(client: TestClient):
    mid = _budget(client)
    seen = _ask(client, "travel_agent", "presupuesto de viaje")
    assert mid in [r["memory"]["id"] for r in seen["memories"]]
    _set_policy(client, "travel_agent", sensitive_categories_require_consent=["travel_budget"])
    seen = _ask(client, "travel_agent", "presupuesto de viaje")
    assert mid not in [r["memory"]["id"] for r in seen["memories"]]
    assert {"reason": "sin consentimiento válido", "count": 1} in seen["exclusions"]


# ---------------------------------------------------------------- M-2 / M-3: pendientes


def test_m2_ingest_never_activates_a_pending(client: TestClient):
    pid = _pending(client, BUDGET_2M)
    body = _ingest(client, "travel_agent", BUDGET_2M).json()  # ya sin require_approval
    assert body["stored_ids"] == [] and body["requires_confirmation"] == [pid]
    assert body["candidates"][0]["policy_decision"] == "require_approval"
    assert [m["id"] for m in _items(client, "travel_agent", "pending")] == [pid]
    assert _items(client, "travel_agent", "active") == []


def test_m2_ingest_with_other_value_updates_pending_and_keeps_it_pending(client: TestClient):
    pid = _pending(client, BUDGET_2M)
    body = _ingest(client, "travel_agent", BUDGET_3M).json()
    assert body["stored_ids"] == [] and body["requires_confirmation"] == [pid]
    pending = _items(client, "travel_agent", "pending")
    assert [(m["id"], m["value"]) for m in pending] == [(pid, "3000000 COP")]
    assert _items(client, "travel_agent", "active") == []


def test_matrix_active_and_pending_allow_other_value_updates_active_only(client: TestClient):
    active = _budget(client, BUDGET_2M)
    pid = _pending(client, BUDGET_3M)
    body = _ingest(client, "travel_agent", BUDGET_4M).json()
    assert body["stored_ids"] == [active]
    assert [(m["id"], m["value"]) for m in _items(client, "travel_agent", "active")] == [
        (active, "4000000 COP")
    ]
    assert [(m["id"], m["value"]) for m in _items(client, "travel_agent", "pending")] == [
        (pid, "3000000 COP")
    ]


def test_matrix_active_and_pending_candidate_equal_to_pending(client: TestClient):
    active = _budget(client, BUDGET_2M)
    pid = _pending(client, BUDGET_3M)
    body = _ingest(client, "travel_agent", BUDGET_3M).json()  # allow, igual al pendiente
    assert body["stored_ids"] == [] and body["requires_confirmation"] == [pid]
    assert [m["id"] for m in _items(client, "travel_agent", "active")] == [active]
    assert [m["id"] for m in _items(client, "travel_agent", "pending")] == [pid]


def test_matrix_active_and_pending_require_approval_updates_pending(client: TestClient):
    active = _budget(client, BUDGET_2M)
    pid = _pending(client, BUDGET_3M)
    body = _ingest(client, "travel_agent", BUDGET_4M, require_approval=True).json()
    assert body["requires_confirmation"] == [pid] and body["stored_ids"] == []
    assert [(m["id"], m["value"]) for m in _items(client, "travel_agent", "active")] == [
        (active, "2000000 COP")
    ]
    assert [(m["id"], m["value"]) for m in _items(client, "travel_agent", "pending")] == [
        (pid, "4000000 COP")
    ]


def test_matrix_active_equal_candidate_is_duplicate_without_pending(client: TestClient):
    active = _budget(client, BUDGET_2M)
    body = _ingest(client, "travel_agent", BUDGET_2M, require_approval=True).json()
    assert body["stored_ids"] == [] and body["requires_confirmation"] == []
    assert [m["id"] for m in _items(client, "travel_agent", "active")] == [active]
    assert _items(client, "travel_agent", "pending") == []


def test_m3_pending_sensitivity_never_lowered_and_consent_stays_pending(client: TestClient):
    _set_policy(client, "travel_agent", sensitive_categories_require_consent=["travel_budget"])
    pid = _pending(client, BUDGET_2M)
    first = _items(client, "travel_agent", "pending")[0]
    assert first["sensitivity"] == "sensitive" and first["consent_status"] == "pending"
    _set_policy(client, "travel_agent", sensitive_categories_require_consent=[])
    _ingest(client, "travel_agent", BUDGET_3M)  # la política ahora permite el dato
    pending = _items(client, "travel_agent", "pending")
    assert [m["id"] for m in pending] == [pid]
    assert pending[0]["value"] == "3000000 COP"
    assert pending[0]["sensitivity"] == "sensitive"
    assert pending[0]["consent_status"] == "pending"
    assert _items(client, "travel_agent", "active") == []
    assert client.post(f"/memories/{pid}/approve").status_code == 403  # sin consentimiento
    assert client.post(f"/memories/{pid}/approve", json={"grant_consent": True}).status_code == 200
    active = _items(client, "travel_agent", "active")[0]
    assert active["consent_status"] == "granted" and active["sensitivity"] == "sensitive"


# ---------------------------------------------------------------- M-5: motivos fuera de eventos


def test_m5_reasons_stay_out_of_events_and_die_with_the_memory(client: TestClient, db_path: Path):
    secret = "Motivo-Privado-Zeta"
    mid = _budget(client)
    assert client.post(f"/memories/{mid}/archive", json={"reason": secret}).status_code == 200
    events = client.get("/events").json()["items"]
    assert secret.lower() not in json.dumps(events).lower()
    archived = next(e for e in events if e["event_type"] == "memory_archived")
    assert archived["details"]["has_reason"] is True
    versions = client.get(f"/memories/{mid}/versions").json()["versions"]
    assert any(secret in (v["change_reason"] or "") for v in versions)  # historial, no evento
    assert client.delete(f"/memories/{mid}").status_code == 200
    data = _db_bytes(db_path)
    for form in _forms(secret):
        assert form not in data


def test_m5_edit_reason_is_not_stored_in_events(client: TestClient):
    secret = "Motivo-Edicion-Zeta"
    mid = _budget(client)
    resp = client.patch(f"/memories/{mid}", json={"importance": 0.9, "change_reason": secret})
    assert resp.status_code == 200
    events = client.get("/events", params={"event_type": "memory_edited"}).json()["items"]
    assert events and secret.lower() not in json.dumps(events).lower()
    assert events[0]["details"]["has_reason"] is True


def test_m5_migration_scrubs_reasons_from_old_events(db_path: Path):
    init_db(db_path)
    conn = get_conn(db_path)
    conn.execute(
        "INSERT INTO memory_events (id, profile_id, event_type, memory_ids_json, details_json, "
        "created_at) VALUES ('evt_old', NULL, 'memory_archived', '[]', "
        "'{\"reason\": \"texto viejo privado\", \"category\": \"x\"}', '2026-01-01T00:00:00Z')"
    )
    conn.commit()
    conn.close()
    init_db(db_path)
    conn = get_conn(db_path)
    raw = conn.execute("SELECT details_json FROM memory_events WHERE id = 'evt_old'").fetchone()[0]
    conn.close()
    assert "texto viejo privado" not in raw
    assert json.loads(raw) == {"category": "x", "has_reason": True}


# ---------------------------------------------------------------- B-1: carrera al crear perfil


def test_b1_profile_creation_race_gives_409(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # Otra petición creó el perfil entre la comprobación y la inserción.
    monkeypatch.setattr(profiles_repo, "get_profile", lambda *_a, **_k: None)
    resp = client.post("/profiles", json={"name": "Travel Agent", "policy": {}})
    assert resp.status_code == 409


def test_b1_concurrent_profile_creation_never_500(client: TestClient):
    def create(_: int) -> int:
        return client.post("/profiles", json={"name": "Carrera Perfil", "policy": {}}).status_code

    with ThreadPoolExecutor(N) as pool:
        codes = list(pool.map(create, range(N)))
    assert sorted(codes) == [201] + [409] * (N - 1)


# ---------------------------------------------------------------- B-2: fallback LIKE sin FTS5


def test_b2_like_fallback_runs_and_escapes_wildcards(db_path: Path):
    init_db(db_path)
    conn = get_conn(db_path)
    conn.executescript(
        "DROP TRIGGER memories_fts_ai; DROP TRIGGER memories_fts_au; "
        "DROP TRIGGER memories_fts_ad; DROP TABLE memories_fts;"
    )
    insert_profile(conn, "travel_agent")
    _mem(conn, content="Vive en Medellin", canonical_key=None)
    _mem(conn, content="Descuento del 50% y 500 euros", canonical_key=None)
    items, total = memories_repo.search_memories(conn, match="", terms=["medellin"])
    assert total == 1 and items[0].content == "Vive en Medellin"
    items, total = memories_repo.search_memories(conn, match="", terms=["50%"])
    assert total == 1 and items[0].content.startswith("Descuento")  # el % es literal
    conn.close()


# ---------------------------------------------------------------- B-3: tamaño del cuerpo


def test_b3_declared_body_over_limit_is_413(client: TestClient):
    body = {"profile_id": "travel_agent", "text": "hola", "extra": "x" * (300 * 1024)}
    assert client.post("/memories/ingest", json=body).status_code == 413


def test_b3_chunked_body_over_limit_is_413(client: TestClient):
    def chunks():
        for _ in range(3):
            yield b"x" * (100 * 1024)

    assert client.post("/memories/ingest", content=chunks(), headers=JSON_HEADERS).status_code == 413


# ---------------------------------------------------------------- B-4: NaN / Infinity


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e400"])
def test_b4_non_finite_value_rejected(client: TestClient, literal: str):
    mid = _budget(client)
    raw = f'{{"value": {literal}}}'.encode()
    assert client.patch(f"/memories/{mid}", content=raw, headers=JSON_HEADERS).status_code == 422
    assert _items(client, "travel_agent", "active")[0]["value"] == "2000000 COP"


# ---------------------------------------------------------------- B-5: Host de tests


def test_b5_testserver_host_is_not_allowed_in_production(settings: Settings):
    with TestClient(create_app(settings)) as client:  # Host por defecto de TestClient
        assert client.get("/health").status_code == 400


# ---------------------------------------------------------------- B-6: surrogates


@pytest.mark.parametrize(
    ("path", "raw"),
    [
        ("/memories/retrieve", b'{"profile_id": "travel_agent", "query": "\\ud800"}'),
        ("/memories/ingest", b'{"profile_id": "travel_agent", "text": "\\ud800"}'),
        ("/profiles", b'{"name": "Rota \\ud800", "policy": {}}'),
    ],
)
def test_b6_lone_surrogate_is_422_and_not_echoed(client: TestClient, path: str, raw: bytes):
    resp = client.post(path, content=raw, headers=JSON_HEADERS)
    assert resp.status_code == 422
    assert all("input" not in err for err in resp.json()["detail"])
    assert client.get("/memories", params={"profile_id": "travel_agent"}).json()["total"] == 0


def test_b6_lone_surrogate_in_value_is_422(client: TestClient):
    mid = _budget(client)
    raw = b'{"value": "\\ud800"}'
    assert client.patch(f"/memories/{mid}", content=raw, headers=JSON_HEADERS).status_code == 422
    assert _items(client, "travel_agent", "active")[0]["value"] == "2000000 COP"
