"""HTTP Edge Middleware: X-Correlation-ID tracing, Security Headers, and SEO X-Robots-Tag."""

from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from src.core.logging_config import correlation_id_ctx

_PRIVATE_PREFIXES = ("/api/v1/",)


class CorrelationAndSecurityMiddleware(BaseHTTPMiddleware):
    """Propagate X-Correlation-ID and enforce defensive security + SEO headers on every response."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming_id = request.headers.get("X-Correlation-ID", "").strip()
        try:
            corr_id = str(uuid.UUID(incoming_id)) if incoming_id else str(uuid.uuid4())
        except ValueError:
            corr_id = str(uuid.uuid4())

        token = correlation_id_ctx.set(corr_id)
        request.state.correlation_id = corr_id
        try:
            response = await call_next(request)
        finally:
            correlation_id_ctx.reset(token)

        response.headers["X-Correlation-ID"] = corr_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        path = request.url.path
        if any(path.startswith(prefix) for prefix in _PRIVATE_PREFIXES):
            response.headers["X-Robots-Tag"] = "noindex, nofollow"

        return response
