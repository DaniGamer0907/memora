"""Aplicación FastAPI de MEMORA.

Arranque: `python -m uvicorn memora.main:app --host 127.0.0.1 --port 8765`
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from memora import __version__
from memora.api.routers import benchmarks, events, graph, health, memories, profiles, providers
from memora.config import Settings, get_settings
from memora.db.connection import init_db
from memora.seed import seed_profiles

logger = logging.getLogger(__name__)

# Solo orígenes locales: Vite (5173), Tauri dev (1420) y el webview de Tauri.
CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        has_fts = init_db(settings.database_path)
        seed_profiles(settings.database_path, settings.profiles_seed_path)
        logger.info(
            "MEMORA listo: db=%s fts5=%s proveedor=%s",
            settings.database_path,
            has_fts,
            settings.memora_provider,
        )
        yield

    app = FastAPI(
        title="MEMORA Memory Engine",
        version=__version__,
        description="Memoria adaptativa por perfil de agente. API local, sin exposición a la red.",
        lifespan=lifespan,
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    for module in (health, profiles, memories, graph, events, providers, benchmarks):
        app.include_router(module.router)

    return app


app = create_app()
