"""Dependencias compartidas por los routers."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated, NoReturn

from fastapi import Depends, HTTPException, Request, status

from memora.config import Settings
from memora.db.connection import get_conn
from memora.domain.models import ErrorResponse


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(settings: Annotated[Settings, Depends(get_app_settings)]) -> Iterator[sqlite3.Connection]:
    """Una conexión por petición; hace commit si el endpoint termina bien."""
    conn = get_conn(settings.database_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbDep = Annotated[sqlite3.Connection, Depends(get_db)]

# Respuesta 501 documentada en OpenAPI para los endpoints aún sin lógica.
NOT_IMPLEMENTED = {501: {"model": ErrorResponse, "description": "Pendiente de un sprint posterior"}}


def not_implemented(sprint: str) -> NoReturn:
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"No implementado todavía (previsto en {sprint})",
    )
