"""Fixtures comunes. Todos los tests usan una BD temporal, nunca data/memora.sqlite3."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from memora.config import Settings
from memora.db.connection import get_conn, init_db
from memora.domain.ids import new_id, utcnow_iso
from memora.main import create_app


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "memora_test.sqlite3"


@pytest.fixture
def settings(db_path: Path) -> Settings:
    # _env_file=None: los tests no dependen del .env del desarrollador.
    return Settings(
        _env_file=None,
        memora_database_path=str(db_path),
        memora_provider="deterministic",
    )


@pytest.fixture
def conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    init_db(db_path)
    connection = get_conn(db_path)
    yield connection
    connection.close()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as test_client:
        yield test_client


def insert_profile(conn: sqlite3.Connection, profile_id: str = "travel_agent") -> str:
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO agent_profiles (id, name, description, policy_json, created_at, updated_at) "
        "VALUES (?, ?, NULL, '{}', ?, ?)",
        (profile_id, profile_id, now, now),
    )
    return profile_id


def insert_memory(
    conn: sqlite3.Connection,
    content: str,
    *,
    profile_id: str = "travel_agent",
    category: str = "destination",
) -> str:
    memory_id = new_id("mem")
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO memories (id, profile_id, scope, kind, category, content, importance, "
        "confidence, sensitivity, consent_status, source, status, created_at, updated_at) "
        "VALUES (?, ?, 'profile', 'semantic', ?, ?, 0.7, 0.9, 'normal', 'not_required', "
        "'test', 'active', ?, ?)",
        (memory_id, profile_id, category, content, now, now),
    )
    return memory_id


def fts_search(conn: sqlite3.Connection, query: str) -> list[str]:
    rows = conn.execute(
        "SELECT m.id FROM memories_fts f JOIN memories m ON m.id = f.memory_id "
        "WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts)",
        (query,),
    ).fetchall()
    return [row["id"] for row in rows]
