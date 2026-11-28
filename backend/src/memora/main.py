"""Aplicación FastAPI de MEMORA.

Arranque: `python -m uvicorn memora.main:app --host 127.0.0.1 --port 8765`
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from memora import __version__
from memora.api.body_limit import BodySizeLimitMiddleware
from memora.api.routers import benchmarks, events, graph, health, memories, profiles, providers
from memora.config import Settings, get_settings
from memora.db.connection import get_conn, init_db
from memora.lifecycle.service import expire_due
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


# Anti DNS-rebinding: solo se atiende a estos Host. Los tests usan base_url=127.0.0.1 (conftest).
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]", "tauri.localhost"]


async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    # Detalle genérico: nada de datos del usuario ni de la excepción en la respuesta.
    logger.error("Error no controlado en %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Error interno"}, status_code=500)


def _plain(part: object) -> object:
    """Texto seguro para JSON: los surrogates sueltos se escapan en vez de romper la respuesta."""
    if isinstance(part, str):
        return part.encode("utf-8", "backslashreplace").decode("utf-8")
    return part


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Sin `input` ni `ctx`: el valor rechazado no vuelve en la respuesta (puede no ser serializable).
    detail = [
        {"loc": [_plain(p) for p in err["loc"]], "msg": _plain(err["msg"]), "type": err["type"]}
        for err in exc.errors()
    ]
    return JSONResponse({"detail": detail}, status_code=422)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        has_fts = init_db(settings.database_path)
        seed_profiles(settings.database_path, settings.profiles_seed_path)
        with closing(get_conn(settings.database_path)) as conn:
            expired = expire_due(conn)
            conn.commit()
        logger.info(
            "MEMORA listo: db=%s fts5=%s proveedor=%s expirados=%d",
            settings.database_path,
            has_fts,
            settings.memora_provider,
            expired,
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
        allow_headers=["content-type"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    app.add_middleware(BodySizeLimitMiddleware)  # el último añadido es el más externo
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unhandled_error)

    for module in (health, profiles, memories, graph, events, providers, benchmarks):
        app.include_router(module.router)

    return app


app = create_app()
