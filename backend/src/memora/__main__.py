"""`python -m memora`: arranca el backend con el host y puerto de la configuración."""

import uvicorn

from memora.config import get_settings


def main() -> None:
    settings = get_settings()
    # access_log desactivado: registraría la query string de GET /memories?q=<texto del usuario>.
    # Si se arranca con `uvicorn memora.main:app` directo, añadir `--no-access-log`.
    uvicorn.run(
        "memora.main:app",
        host=settings.memora_host,
        port=settings.serving_port,
        access_log=False,
    )


if __name__ == "__main__":
    main()
