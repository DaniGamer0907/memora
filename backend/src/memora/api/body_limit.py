"""Límite del tamaño del cuerpo de cada petición (413).

Puro ASGI para poder cortar también las peticiones sin `Content-Length` (chunked): al superar el
límite, el endpoint recibe un cuerpo truncado y la respuesta que llega al cliente se sustituye
por un 413. Las respuestas de los endpoints nunca salen para una petición demasiado grande.
"""

from __future__ import annotations

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 256 * 1024


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = _declared_length(scope)
        if declared is not None and declared > self.max_bytes:
            await _send_too_large(send)
            return

        state = {"received": 0, "too_large": False}

        async def limited_receive() -> Message:
            message = await receive()
            if message["type"] == "http.request" and not state["too_large"]:
                state["received"] += len(message.get("body", b""))
                if state["received"] > self.max_bytes:
                    state["too_large"] = True
                    return {"type": "http.request", "body": b"", "more_body": False}
            return message

        async def guarded_send(message: Message) -> None:
            if not state["too_large"]:
                await send(message)
            elif message["type"] == "http.response.start":
                await _send_too_large(send)  # la respuesta del endpoint se descarta

        await self.app(scope, limited_receive, guarded_send)


def _declared_length(scope: Scope) -> int | None:
    for name, value in scope["headers"]:
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


async def _send_too_large(send: Send) -> None:
    body = json.dumps(
        {"detail": f"Cuerpo de la petición demasiado grande (máximo {MAX_BODY_BYTES // 1024} KB)"}
    ).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
