"""Acceso SQL a `agent_profiles`."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from memora.domain.ids import utcnow_iso
from memora.domain.models import AgentProfile, ProfilePolicy


def _tolerant_policy(raw: dict[str, Any]) -> dict[str, Any]:
    """Un perfil guardado con TTL fuera de rango (BD antigua) no debe tumbar la ingesta:
    se acota a [1, 3650] y lo que no es un entero pasa a «sin expiración»."""
    days = raw.get("retention_days")
    if isinstance(days, dict):
        raw = {
            **raw,
            "retention_days": {
                k: (min(max(v, 1), 3650) if isinstance(v, int) and not isinstance(v, bool) else None)
                for k, v in days.items()
            },
        }
    return raw


def _row_to_profile(row: sqlite3.Row) -> AgentProfile:
    return AgentProfile(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        policy=ProfilePolicy.model_validate(_tolerant_policy(json.loads(row["policy_json"]))),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def list_profiles(conn: sqlite3.Connection) -> list[AgentProfile]:
    rows = conn.execute(
        "SELECT id, name, description, policy_json, created_at, updated_at "
        "FROM agent_profiles ORDER BY created_at, rowid"
    ).fetchall()
    return [_row_to_profile(row) for row in rows]


def get_profile(conn: sqlite3.Connection, profile_id: str) -> AgentProfile | None:
    row = conn.execute(
        "SELECT id, name, description, policy_json, created_at, updated_at "
        "FROM agent_profiles WHERE id = ?",
        (profile_id,),
    ).fetchone()
    return None if row is None else _row_to_profile(row)


def create_profile(
    conn: sqlite3.Connection,
    *,
    profile_id: str,
    name: str,
    description: str | None,
    policy: ProfilePolicy,
) -> AgentProfile:
    """Inserta un perfil nuevo. Lanza sqlite3.IntegrityError si el ID ya existe."""
    now = utcnow_iso()
    conn.execute(
        "INSERT INTO agent_profiles (id, name, description, policy_json, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (profile_id, name, description, policy.model_dump_json(), now, now),
    )
    profile = get_profile(conn, profile_id)
    assert profile is not None
    return profile


def update_profile(
    conn: sqlite3.Connection,
    profile_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
    policy: ProfilePolicy | None = None,
) -> AgentProfile | None:
    """Actualiza solo los campos dados (None = no tocar). Devuelve None si no existe."""
    sets = ["updated_at = ?"]
    params: list[Any] = [utcnow_iso()]
    if name is not None:
        sets.append("name = ?")
        params.append(name)
    if description is not None:
        sets.append("description = ?")
        params.append(description)
    if policy is not None:
        sets.append("policy_json = ?")
        params.append(policy.model_dump_json())
    cursor = conn.execute(
        f"UPDATE agent_profiles SET {', '.join(sets)} WHERE id = ?", [*params, profile_id]
    )
    if cursor.rowcount == 0:
        return None
    return get_profile(conn, profile_id)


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
