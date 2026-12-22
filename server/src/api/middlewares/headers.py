"""HTTP security and correlation-ID headers middleware for Litestar."""

from __future__ import annotations

import uuid

from litestar.datastructures import MutableScopeHeaders
from litestar.middleware import AbstractMiddleware
from litestar.types import Message, Receive, Scope, Send


class SecurityHeadersMiddleware(AbstractMiddleware):
    """Attach correlation ID and defensive HTTP security headers to every response."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        req_headers = dict(scope.get("headers") or [])
        correlation_id = req_headers.get(b"x-correlation-id", b"").decode("latin-1") or str(
            uuid.uuid4()
        )

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableScopeHeaders.from_message(message=message)
                headers["X-Correlation-ID"] = correlation_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
            await send(message)

        await self.app(scope, receive, send_with_headers)
