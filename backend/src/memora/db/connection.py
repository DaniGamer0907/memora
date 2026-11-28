"""Conexión SQLite (stdlib, sin ORM) e inicialización idempotente del esquema."""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 4  # v4 (Sprint 3): trigger de orden canónico en memory_relations (sin migración de datos)
_FTS_MARKER = "-- @@FTS5@@"
# Texto con el que la versión 1/2 registraba la sustitución al aprobar (ver ingestion.service).
_LEGACY_SUBSTITUTION_REASON = "Sustituye al recuerdo activo anterior al aprobarse"


def get_conn(db_path: Path | str) -> sqlite3.Connection:
    """Abre una conexión con claves foráneas activas y filas tipo dict.

    `check_same_thread=False` porque FastAPI puede crear y usar la conexión de
    una petición en hilos distintos del threadpool; nunca se comparte entre
    peticiones.
    """
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Los borrados sobrescriben las páginas liberadas: el texto de un recuerdo eliminado no
    # debe quedar en el archivo .sqlite3.
    conn.execute("PRAGMA secure_delete = ON")
    return conn


def begin_write(conn: sqlite3.Connection) -> None:
    """Abre una transacción de escritura (BEGIN IMMEDIATE) para leer-y-luego-escribir sin carreras.

    Idempotente si ya hay una transacción abierta en la conexión.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")


def checkpoint_truncate(conn: sqlite3.Connection) -> None:
    """Vacía el WAL en el archivo principal (tras un borrado definitivo). Requiere sin transacción."""
    conn.commit()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()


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
            # Sobrescribe los términos borrados del índice en disco (no solo las páginas SQLite).
            # 'secure-delete' requiere SQLite >= 3.44; en versiones anteriores se omite.
            try:
                conn.execute(
                    "INSERT INTO memories_fts(memories_fts, rank) VALUES ('secure-delete', 1)"
                )
            except sqlite3.OperationalError:
                logger.warning(
                    "SQLite %s sin 'secure-delete' en FTS5: el indice no sobrescribe terminos borrados",
                    sqlite3.sqlite_version,
                )
        else:
            logger.warning("SQLite sin FTS5: la búsqueda léxica quedará degradada")
        _migrate_unique_vigente(conn)
        _migrate_version_origin(conn)
        _scrub_event_reasons(conn)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    return has_fts


def _migrate_version_origin(conn: sqlite3.Connection) -> None:
    """Copias del valor anterior en `memory_versions` atadas a su recuerdo de origen.

    Antes, al aprobar un recuerdo que sustituía a otro, el valor del sustituido se copiaba en el
    historial del nuevo sin enlace: al borrar el sustituido, la copia quedaba. Las copias
    antiguas se vinculan a su origen (cualquier estado, mismo perfil y clave, mismo valor); si el
    origen ya no existe, la copia es exactamente ese residuo y se elimina.
    """
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(memory_versions)")}
    if "source_memory_id" not in columns:
        conn.execute(
            "ALTER TABLE memory_versions ADD COLUMN source_memory_id TEXT "
            "REFERENCES memories(id) ON DELETE CASCADE"
        )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_versions_source ON memory_versions(source_memory_id)"
    )
    legacy = conn.execute(
        "SELECT v.id, v.memory_id, v.previous_value_json, m.profile_id, m.canonical_key "
        "FROM memory_versions v JOIN memories m ON m.id = v.memory_id "
        "WHERE v.source_memory_id IS NULL AND v.change_reason = ?",
        (_LEGACY_SUBSTITUTION_REASON,),
    ).fetchall()
    for row in legacy:
        origin = conn.execute(
            "SELECT id FROM memories WHERE profile_id = ? AND canonical_key IS ? "
            "AND value_json IS ? AND id <> ? ORDER BY rowid DESC LIMIT 1",
            (row["profile_id"], row["canonical_key"], row["previous_value_json"], row["memory_id"]),
        ).fetchone()
        if origin is None:
            conn.execute("DELETE FROM memory_versions WHERE id = ?", (row["id"],))
        else:
            conn.execute(
                "UPDATE memory_versions SET source_memory_id = ? WHERE id = ?",
                (origin["id"], row["id"]),
            )
    if legacy:
        logger.info("Migración: %d copias de valor anterior revisadas", len(legacy))


def _scrub_event_reasons(conn: sqlite3.Connection) -> None:
    """Los eventos no guardan texto libre del usuario: el motivo pasa a un indicador `has_reason`."""
    rows = conn.execute(
        "SELECT id, details_json FROM memory_events WHERE details_json LIKE '%\"reason\"%'"
    ).fetchall()
    for row in rows:
        details = json.loads(row["details_json"])
        if "reason" not in details:
            continue
        details["has_reason"] = bool(details.pop("reason"))
        conn.execute(
            "UPDATE memory_events SET details_json = ? WHERE id = ?",
            (json.dumps(details, ensure_ascii=False), row["id"]),
        )


def _migrate_unique_vigente(conn: sqlite3.Connection) -> None:
    """Índice único: una sola fila active y una sola pending por (perfil, clave canónica).

    Por estado (no solo activo+pendiente juntos) porque el flujo «activo + valor nuevo que
    requiere aprobación» crea un pendiente con la misma clave que convive con el activo hasta
    aprobarse. En BD preexistentes con duplicados se archivan los sobrantes (se conserva el más
    reciente) antes de crear el índice.
    """
    conn.execute(
        """
        UPDATE memories SET status = 'archived'
        WHERE canonical_key IS NOT NULL AND status IN ('active', 'pending')
          AND rowid NOT IN (
            SELECT MAX(rowid) FROM memories
            WHERE canonical_key IS NOT NULL AND status IN ('active', 'pending')
            GROUP BY profile_id, canonical_key, status)
        """
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_memories_unique_vigente "
        "ON memories(profile_id, canonical_key, status) "
        "WHERE canonical_key IS NOT NULL AND status IN ('active', 'pending')"
    )
