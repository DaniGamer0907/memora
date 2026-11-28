from __future__ import annotations

import sqlite3

import pytest
from conftest import fts_search, insert_profile

from memora.domain.enums import MemoryStatus
from memora.repositories import events, memories, versions


def _mem(conn: sqlite3.Connection, **over):
    args = dict(
        profile_id="travel_agent",
        scope="profile",
        kind="semantic",
        category="destination",
        canonical_key="travel.destination",
        subject="usuario",
        predicate="prefiere",
        value={"city": "Medellín"},
        content="Prefiere viajar a Medellín",
        importance=0.7,
        confidence=0.9,
        sensitivity="normal",
        consent_status="not_required",
        source="test",
        status="active",
        expires_at=None,
    )
    args.update(over)
    return memories.insert_memory(conn, **args)


@pytest.fixture
def pconn(conn: sqlite3.Connection) -> sqlite3.Connection:
    insert_profile(conn, "travel_agent")
    insert_profile(conn, "other")
    return conn


def test_insert_y_get(pconn: sqlite3.Connection) -> None:
    mem = _mem(pconn)
    assert mem.id.startswith("mem_") and mem.value == {"city": "Medellín"}
    assert mem.created_at == mem.updated_at and mem.access_count == 0
    assert memories.get_memory(pconn, mem.id) == mem
    assert memories.get_memory(pconn, "mem_nope") is None


def test_find_by_canonical_key_ignora_archivados_y_eliminados(pconn: sqlite3.Connection) -> None:
    old = _mem(pconn, status="archived")
    _mem(pconn, status="deleted")
    _mem(pconn, profile_id="other")
    assert memories.find_by_canonical_key(
        pconn, profile_id="travel_agent", canonical_key="travel.destination"
    ) is None
    pending = _mem(pconn, status="pending")
    found = memories.find_by_canonical_key(
        pconn, profile_id="travel_agent", canonical_key="travel.destination"
    )
    assert found is not None and found.id == pending.id
    explicit = memories.find_by_canonical_key(
        pconn,
        profile_id="travel_agent",
        canonical_key="travel.destination",
        statuses=(MemoryStatus.ARCHIVED,),
    )
    assert explicit is not None and explicit.id == old.id


def test_list_memories_filtros_y_paginacion(pconn: sqlite3.Connection) -> None:
    for i in range(3):
        _mem(pconn, content=f"destino {i}", canonical_key=f"travel.destination.{i}")
    _mem(pconn, category="budget", kind="episodic", status="pending")
    _mem(pconn, profile_id="other")
    items, total = memories.list_memories(pconn, profile_id="travel_agent")
    assert total == 4 and len(items) == 4
    page, total = memories.list_memories(pconn, profile_id="travel_agent", limit=2, offset=3)
    assert total == 4 and len(page) == 1
    assert memories.list_memories(pconn, profile_id="travel_agent", status="pending")[1] == 1
    assert memories.list_memories(pconn, category="budget")[1] == 1
    assert memories.list_memories(pconn, kind="episodic")[1] == 1
    assert memories.list_memories(pconn, scope="shared")[1] == 0
    assert memories.list_memories(pconn)[1] == 5


def test_update_memory_fields(pconn: sqlite3.Connection) -> None:
    mem = _mem(pconn)
    updated = memories.update_memory_fields(
        pconn,
        mem.id,
        value={"city": "Cartagena"},
        content="Ahora prefiere Cartagena",
        importance=0.4,
        confidence=0.5,
        expires_at="2030-01-01T00:00:00.000Z",
        consent_status="granted",
    )
    assert updated.value == {"city": "Cartagena"} and updated.importance == 0.4
    assert updated.expires_at == "2030-01-01T00:00:00.000Z"
    assert updated.consent_status == "granted"
    assert updated.updated_at >= mem.updated_at and updated.created_at == mem.created_at
    assert memories.update_memory_fields(pconn, mem.id, expires_at=None).expires_at is None
    assert memories.update_memory_fields(pconn, mem.id, value=None).value is None
    with pytest.raises(ValueError):
        memories.update_memory_fields(pconn, mem.id, profile_id="other")
    with pytest.raises(KeyError):
        memories.update_memory_fields(pconn, "mem_nope", content="x")


def test_set_status(pconn: sqlite3.Connection) -> None:
    mem = _mem(pconn)
    assert memories.set_status(pconn, mem.id, MemoryStatus.ARCHIVED).status == "archived"
    with pytest.raises(sqlite3.IntegrityError):
        memories.set_status(pconn, mem.id, "inventado")


def test_fts_sincronizado(pconn: sqlite3.Connection) -> None:
    mem = _mem(pconn, content="Le gusta Medellín")
    assert fts_search(pconn, "medellin") == [mem.id]
    memories.update_memory_fields(pconn, mem.id, content="Le gusta Cartagena")
    assert fts_search(pconn, "medellin") == []
    assert fts_search(pconn, "cartagena") == [mem.id]
    # cambiar solo el estado no rompe el índice
    memories.set_status(pconn, mem.id, "archived")
    assert fts_search(pconn, "cartagena") == [mem.id]
    pconn.execute("DELETE FROM memories WHERE id = ?", (mem.id,))
    assert fts_search(pconn, "cartagena") == []


def test_versiones(pconn: sqlite3.Connection) -> None:
    mem = _mem(pconn)
    v1 = versions.add_version(
        pconn,
        memory_id=mem.id,
        previous_value={"city": "Medellín"},
        new_value={"city": "Cartagena"},
        change_reason="usuario corrigió",
        source="user_message",
    )
    versions.add_version(
        pconn, memory_id=mem.id, previous_value=None, new_value="x", change_reason=None, source=None
    )
    listed = versions.list_versions(pconn, mem.id)
    assert [v.id for v in listed][0] == v1.id and len(listed) == 2
    assert listed[0].previous_value == {"city": "Medellín"} and listed[1].previous_value is None
    assert versions.list_versions(pconn, "mem_nope") == []


def test_eventos(pconn: sqlite3.Connection) -> None:
    mem = _mem(pconn)
    ev = events.log_event(
        pconn,
        event_type="memory_created",
        profile_id="travel_agent",
        memory_ids=(mem.id,),
        details={"category": "destination"},
    )
    events.log_event(pconn, event_type="profile_updated", profile_id="other")
    events.log_event(pconn, event_type="system")
    assert ev.memory_ids == [mem.id] and ev.details == {"category": "destination"}
    items, total = events.list_events(pconn, limit=50, offset=0)
    assert total == 3 and items[0].event_type == "system"  # más reciente primero
    assert items[-1].id == ev.id and items[-1].memory_ids == [mem.id]
    assert events.list_events(pconn, profile_id="travel_agent")[1] == 1
    assert events.list_events(pconn, event_type="profile_updated")[1] == 1
    page, total = events.list_events(pconn, limit=1, offset=1)
    assert total == 3 and len(page) == 1
