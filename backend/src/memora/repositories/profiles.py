"""Acceso SQL a `agent_profiles`."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from memora.domain.ids import utcnow_iso
from memora.domain.models import AgentProfile, ProfilePolicy


def _row_to_profile(row: sqlite3.Row) -> AgentProfile:
    return AgentProfile(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        policy=ProfilePolicy.model_validate(json.loads(row["policy_json"])),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def list_profiles(conn: sqlite3.Connection) -> list[AgentProfile]:
    rows = conn.execute(
        "SELECT id, name, description, policy_json, created_at, updated_at "
        "FROM agent_profiles ORDER BY created_at, rowid"
    ).fetchall()
    return [_row_to_profile(row) for row in rows]


def insert_if_missing(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    name: str,
    description: str | None,
    policy: dict[str, Any],
) -> bool:
    """Inserta el perfil solo si no existe. Devuelve True si lo creó."""
    now = utcnow_iso()
    cursor = conn.execute(
        "INSERT INTO agent_profiles (id, name, description, policy_json, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
        (profile_id, name, description, json.dumps(policy, ensure_ascii=False), now, now),
    )
    return cursor.rowcount == 1
