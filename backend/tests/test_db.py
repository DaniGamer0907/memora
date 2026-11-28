from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from memora.config import REPO_ROOT, Settings
from memora.db.connection import fts5_available, get_conn, init_db

from conftest import fts_search, insert_memory, insert_profile

TABLES = {"agent_profiles", "memories", "memory_versions", "memory_relations", "memory_events"}


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger')")
    return {row["name"] for row in rows}


def test_fts5_is_available_in_this_python(conn: sqlite3.Connection) -> None:
    assert fts5_available(conn)


def test_init_db_creates_schema(conn: sqlite3.Connection) -> None:
    names = _table_names(conn)
    assert TABLES <= names
    assert {"memories_fts", "memories_fts_ai", "memories_fts_au", "memories_fts_ad"} <= names
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 3


def test_init_db_is_idempotent_and_keeps_data(db_path: Path) -> None:
    assert init_db(db_path) is True
    with get_conn(db_path) as conn:
        insert_profile(conn)
        memory_id = insert_memory(conn, "El destino indicado es Medellín.")
    conn.close()

    assert init_db(db_path) is True
    assert init_db(db_path) is True

    conn = get_conn(db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 1
        # El reindexado de arranque no duplica filas en el índice.
        assert conn.execute("SELECT COUNT(*) FROM memories_fts").fetchone()[0] == 1
        assert fts_search(conn, "medellin") == [memory_id]
    finally:
        conn.close()


def test_fts_query_without_accents_finds_accented_text(conn: sqlite3.Connection) -> None:
    insert_profile(conn)
    city = insert_memory(conn, "DemoUser vive actualmente en Medellín.")
    program = insert_memory(conn, "DemoUser estudia Ingeniería de Sistemas.")
    conn.commit()

    assert fts_search(conn, "medellin") == [city]
    assert fts_search(conn, "MEDELLÍN") == [city]
    assert fts_search(conn, "ingenieria") == [program]
    assert fts_search(conn, "bogota") == []


def test_fts_follows_updates_and_deletes(conn: sqlite3.Connection) -> None:
    insert_profile(conn)
    memory_id = insert_memory(conn, "El presupuesto de viaje es 2.000.000 COP.")
    conn.commit()
    assert fts_search(conn, "presupuesto") == [memory_id]

    conn.execute("UPDATE memories SET content = ? WHERE id = ?", ("Vive en Bogotá.", memory_id))
    conn.commit()
    assert fts_search(conn, "presupuesto") == []
    assert fts_search(conn, "bogota") == [memory_id]

    conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
    conn.commit()
    assert fts_search(conn, "bogota") == []


def test_foreign_keys_are_enforced(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert_memory(conn, "Recuerdo sin perfil.", profile_id="no_existe")


def test_data_persists_after_reopening_connection(db_path: Path) -> None:
    init_db(db_path)
    first = get_conn(db_path)
    insert_profile(first)
    memory_id = insert_memory(first, "DemoUser vive actualmente en Medellín.")
    first.commit()
    first.close()

    second = get_conn(db_path)
    try:
        row = second.execute("SELECT content FROM memories WHERE id = ?", (memory_id,)).fetchone()
        assert row["content"] == "DemoUser vive actualmente en Medellín."
        assert fts_search(second, "medellin") == [memory_id]
    finally:
        second.close()


def test_database_path_is_resolved_from_repo_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    settings = Settings(_env_file=None, memora_database_path="./data/memora.sqlite3")
    assert settings.database_path == (REPO_ROOT / "data" / "memora.sqlite3").resolve()
    assert (REPO_ROOT / "examples" / "agent_profiles.json").is_file()
