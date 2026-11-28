"""Configuración del backend, leída del `.env` de la raíz del repo.

Los nombres de campo coinciden (sin distinguir mayúsculas) con las variables
de `.env.example`. Las rutas relativas se resuelven contra la raíz del repo,
nunca contra el directorio de trabajo.

Dos modos (`MEMORA_DEPLOY_MODE`):
- `local` (por defecto): app de escritorio. Solo loopback; Host y CORS fijos.
- `hosted`: despliegue en Render. Bind 0.0.0.0, puerto de `PORT`, y Host/CORS
  adicionales solo desde variables explícitas. La API sigue sin autenticación.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/src/memora/config.py -> raíz del repo
REPO_ROOT = Path(__file__).resolve().parents[3]


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
HOSTED_BIND_HOSTS = LOOPBACK_HOSTS | {"0.0.0.0"}
# Host aceptados en modo local (anti DNS-rebinding). "tauri.localhost" es el webview de Tauri.
LOCAL_TRUSTED_HOSTS = ["127.0.0.1", "localhost", "[::1]", "tauri.localhost"]


def _split_list(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Proveedor: "deterministic" (pruebas, por defecto), "ollama" u "openai_compat"
    memora_provider: str = "deterministic"
    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "qwen3:4b"
    ollama_embedding_model: str = "nomic-embed-text"

    openai_compatible_base_url: str = ""
    openai_compatible_api_key: SecretStr = SecretStr("")
    openai_compatible_model: str = ""

    memora_deploy_mode: Literal["local", "hosted"] = "local"
    memora_host: str = "127.0.0.1"
    memora_port: int = 8765
    memora_database_path: str = "./data/memora.sqlite3"

    # Solo modo hosted. Render asigna PORT y RENDER_EXTERNAL_HOSTNAME en los servicios web.
    render_port: int | None = Field(default=None, validation_alias="PORT")
    render_external_hostname: str = Field(default="", validation_alias="RENDER_EXTERNAL_HOSTNAME")
    # Hosts adicionales (lista separada por comas), p. ej. un dominio propio.
    memora_allowed_hosts: str = ""
    # Orígenes https exactos del front alojado, separados por comas. Nada de comodín "*".
    memora_cors_origins: str = ""

    @field_validator("memora_host")
    @classmethod
    def _normalize_host(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def _check_deploy_mode(self) -> Settings:
        if not self.is_hosted:
            if self.memora_host not in LOOPBACK_HOSTS:
                raise ValueError(
                    f"MEMORA_HOST={self.memora_host!r} no permitido: la API sin autenticación "
                    f"solo puede escuchar en loopback ({', '.join(sorted(LOOPBACK_HOSTS))})."
                )
            return self

        if self.memora_host not in HOSTED_BIND_HOSTS:
            raise ValueError(
                f"MEMORA_HOST={self.memora_host!r} no permitido en modo hosted: usa 0.0.0.0 "
                f"(o loopback para pruebas locales)."
            )
        for host in self.trusted_hosts:
            if "/" in host or "*" in host or "://" in host or " " in host:
                raise ValueError(f"Host {host!r} no válido: escribe solo el nombre de host.")
        for origin in self.extra_cors_origins:
            if not _is_exact_https_origin(origin):
                raise ValueError(
                    f"Origen {origin!r} no válido: usa https://host exacto, sin barra final "
                    "ni comodines."
                )
        return self

    @property
    def is_hosted(self) -> bool:
        return self.memora_deploy_mode == "hosted"

    @property
    def serving_port(self) -> int:
        """Puerto de escucha: en hosted, el que asigna Render (`PORT`) tiene prioridad."""
        if self.is_hosted and self.render_port:
            return self.render_port
        return self.memora_port

    @property
    def trusted_hosts(self) -> list[str]:
        """Valores permitidos en la cabecera Host (TrustedHostMiddleware)."""
        if not self.is_hosted:
            return list(LOCAL_TRUSTED_HOSTS)
        hosts = [self.render_external_hostname.strip().lower(), *_split_list(self.memora_allowed_hosts)]
        return [host for host in hosts if host]

    @property
    def extra_cors_origins(self) -> list[str]:
        """Orígenes CORS añadidos a los locales. Solo en hosted."""
        if not self.is_hosted:
            return []
        return _split_list(self.memora_cors_origins)

    @property
    def database_path(self) -> Path:
        path = Path(self.memora_database_path).expanduser()
        if not path.is_absolute():
            path = REPO_ROOT / path
        return path.resolve()

    @property
    def profiles_seed_path(self) -> Path:
        return REPO_ROOT / "examples" / "agent_profiles.json"

    @property
    def has_openai_compatible_key(self) -> bool:
        return bool(self.openai_compatible_api_key.get_secret_value())


def _is_exact_https_origin(origin: str) -> bool:
    if "*" in origin:
        return False
    parts = urlsplit(origin)
    return (
        parts.scheme == "https"
        and bool(parts.hostname)
        and parts.path == ""
        and not parts.query
        and not parts.fragment
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
