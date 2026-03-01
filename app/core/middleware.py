"""Middleware for security, observability, and reliability."""
import time
import uuid

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core import config
from app.core.logging import get_logger

logger = get_logger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Add request ID to all requests for tracing."""

    async def dispatch(self, request: Request, call_next):
        # Get or generate request ID
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))

        # Store in request state for access in handlers
        request.state.request_id = request_id

        # Log request start
        start_time = time.time()
        logger.info(
            "Request started",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "client": request.client.host if request.client else None,
            },
        )

        try:
            response = await call_next(request)

            # Add request ID to response headers
            response.headers["X-Request-ID"] = request_id

            # Log request completion
            duration = time.time() - start_time
            logger.info(
                "Request completed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": round(duration * 1000, 2),
                },
            )

            return response

        except Exception as exc:
            duration = time.time() - start_time
            logger.error(
                "Request failed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": round(duration * 1000, 2),
                    "error": str(exc),
                },
                exc_info=True,
            )
            raise


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Protect /api/* endpoints with optional API key.

    OAuth routes (/api/auth/qbo/start, /api/auth/qbo/callback) are exempt
    because browser redirects cannot include custom headers.
    """

    # Exact paths that are always allowed without API key
    ALLOWLIST = {
        "/health",
        "/ready",
        "/metrics",
        "/api/auth/qbo/start",
        "/api/auth/qbo/callback",
    }

    async def dispatch(self, request: Request, call_next):
        configured_api_key = config.settings.API_KEY

        # Skip if API_KEY not configured (open mode for easy local dev)
        if not configured_api_key:
            return await call_next(request)

        # Allow specific paths without API key (health, metrics, OAuth flows)
        if request.url.path in self.ALLOWLIST:
            return await call_next(request)

        # Check API key for all other /api/* endpoints
        if request.url.path.startswith("/api/"):
            api_key = request.headers.get("X-API-Key")

            if not api_key:
                logger.warning(
                    "API key missing",
                    extra={
                        "request_id": getattr(request.state, "request_id", "unknown"),
                        "path": request.url.path,
                        "client": request.client.host if request.client else None,
                    },
                )
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "API key required. Provide X-API-Key header."},
                )

            if api_key != configured_api_key:
                logger.warning(
                    "Invalid API key",
                    extra={
                        "request_id": getattr(request.state, "request_id", "unknown"),
                        "path": request.url.path,
                        "client": request.client.host if request.client else None,
                    },
                )
                return JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": "Invalid API key"})

        return await call_next(request)
