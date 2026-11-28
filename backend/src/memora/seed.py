"""Carga inicial idempotente de perfiles desde `examples/agent_profiles.json`."""

from __future__ import annotations

import json
import logging
from contextlib import closing
from pathlib import Path

from memora.db.connection import get_conn
from memora.domain.models import ProfilePolicy
from memora.repositories import profiles as profiles_repo

logger = logging.getLogger(__name__)


def seed_profiles(db_path: Path | str, seed_path: Path | str) -> int:
    """Inserta los perfiles que falten. Devuelve cuántos creó.

    No sobrescribe perfiles existentes: una política editada por el usuario
    sobrevive a los reinicios.
    """
    seed_file = Path(seed_path)
    if not seed_file.is_file():
        logger.warning("Seed de perfiles no encontrado: %s", seed_file)
        return 0

    entries = json.loads(seed_file.read_text(encoding="utf-8"))
    created = 0
    with closing(get_conn(db_path)) as conn, conn:
        for entry in entries:
            policy = ProfilePolicy.model_validate(entry["policy"])
            created += profiles_repo.insert_if_missing(
                conn,
                profile_id=entry["id"],
                name=entry["name"],
                description=entry.get("description"),
                policy=policy.model_dump(),
            )
    if created:
        logger.info("Seed: %d perfiles creados", created)
    return created
