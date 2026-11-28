"""`python -m memora`: arranca el backend con el host y puerto de la configuración."""

import uvicorn

from memora.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run("memora.main:app", host=settings.memora_host, port=settings.memora_port)


if __name__ == "__main__":
    main()
