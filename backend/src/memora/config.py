"""Configuración del backend, leída del `.env` de la raíz del repo.

Los nombres de campo coinciden (sin distinguir mayúsculas) con las variables
de `.env.example`. Las rutas relativas se resuelven contra la raíz del repo,
nunca contra el directorio de trabajo.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/src/memora/config.py -> raíz del repo
REPO_ROOT = Path(__file__).resolve().parents[3]


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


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

    memora_host: str = "127.0.0.1"
    memora_port: int = 8765
    memora_database_path: str = "./data/memora.sqlite3"

    @field_validator("memora_host")
    @classmethod
    def _loopback_only(cls, value: str) -> str:
        if value.strip().lower() not in LOOPBACK_HOSTS:
            raise ValueError(
                f"MEMORA_HOST={value!r} no permitido: la API sin autenticación solo puede "
                f"escuchar en loopback ({', '.join(sorted(LOOPBACK_HOSTS))})."
            )
        return value.strip().lower()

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
