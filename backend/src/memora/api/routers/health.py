from __future__ import annotations

import logging
import sqlite3
from contextlib import closing

from fastapi import APIRouter

from memora import __version__
from memora.api.deps import SettingsDep
from memora.config import Settings
from memora.db.connection import fts_index_ready, get_conn
from memora.domain.enums import ProviderName
from memora.domain.ids import utcnow_iso
from memora.domain.models import DatabaseHealth, HealthResponse, ProviderHealth

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


def _database_health(settings: Settings) -> DatabaseHealth:
    path = settings.database_path
    try:
        with closing(get_conn(path)) as conn:
            schema_version = conn.execute("PRAGMA user_version").fetchone()[0]
            profiles_count = conn.execute("SELECT COUNT(*) FROM agent_profiles").fetchone()[0]
            fts5 = fts_index_ready(conn)
    except sqlite3.Error as exc:
        logger.exception("Health: la base de datos no responde")
        return DatabaseHealth(ok=False, path=str(path), fts5=False, error=type(exc).__name__)
    return DatabaseHealth(
        ok=True,
        path=str(path),
        fts5=fts5,
        schema_version=schema_version,
        profiles_count=profiles_count,
    )


def _provider_health(settings: Settings) -> ProviderHealth:
    """Solo configuración no secreta; la conectividad se prueba en /providers/test."""
    name = settings.memora_provider
    if name == ProviderName.OLLAMA:
        return ProviderHealth(
            configured=name,
            is_test_provider=False,
            chat_model=settings.ollama_chat_model,
            embedding_model=settings.ollama_embedding_model,
            base_url=settings.ollama_base_url,
            has_api_key=False,
        )
    if name == ProviderName.OPENAI_COMPAT:
        return ProviderHealth(
            configured=name,
            is_test_provider=False,
            chat_model=settings.openai_compatible_model or None,
            base_url=settings.openai_compatible_base_url or None,
            has_api_key=settings.has_openai_compatible_key,
        )
    return ProviderHealth(
        configured=name,
        is_test_provider=name == ProviderName.DETERMINISTIC,
        has_api_key=False,
    )


@router.get("/health", response_model=HealthResponse, summary="Estado del backend y proveedores")
def health(settings: SettingsDep) -> HealthResponse:
    database = _database_health(settings)
    return HealthResponse(
        status="ok" if database.ok and database.fts5 else "degraded",
        version=__version__,
        time=utcnow_iso(),
        database=database,
        provider=_provider_health(settings),
    )
