"""Conexión SQLite (stdlib, sin ORM) e inicialización idempotente del esquema."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 1
_FTS_MARKER = "-- @@FTS5@@"


def get_conn(db_path: Path | str) -> sqlite3.Connection:
    """Abre una conexión con claves foráneas activas y filas tipo dict.

    `check_same_thread=False` porque FastAPI puede crear y usar la conexión de
    una petición en hilos distintos del threadpool; nunca se comparte entre
    peticiones.
    """
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def fts5_available(conn: sqlite3.Connection) -> bool:
    """Comprueba que el SQLite de este Python trae el módulo FTS5."""
    try:
        conn.execute("CREATE VIRTUAL TABLE temp.memora_fts5_probe USING fts5(x)")
        conn.execute("DROP TABLE temp.memora_fts5_probe")
        return True
    except sqlite3.OperationalError:
        return False


def fts_index_ready(conn: sqlite3.Connection) -> bool:
    """True si la tabla `memories_fts` existe y es consultable."""
    try:
        conn.execute("SELECT 1 FROM memories_fts LIMIT 1").fetchall()
        return True
    except sqlite3.OperationalError:
        return False


def init_db(db_path: Path | str) -> bool:
    """Crea tablas, índices y FTS5 si faltan. Devuelve si FTS5 quedó activo.

    Se puede llamar en cada arranque: todo el DDL usa IF NOT EXISTS.
    """
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    core_sql, _, fts_sql = SCHEMA_PATH.read_text(encoding="utf-8").partition(_FTS_MARKER)

    with closing(get_conn(path)) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(core_sql)
        has_fts = fts5_available(conn)
        if has_fts:
            conn.executescript(fts_sql)
        else:
            logger.warning("SQLite sin FTS5: la búsqueda léxica quedará degradada")
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    return has_fts
