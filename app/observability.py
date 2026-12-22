"""Structured logs, request IDs, timing, security headers and a small rate limiter."""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

log = logging.getLogger("ledgerwatch.access")
QUIET_PATHS = {"/api/health", "/api/ready"}

# The console loads nothing from other origins: no CDNs, no inline scripts.
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        entry.update(getattr(record, "fields", {}))
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True  # replaced by the access log below
    logging.getLogger("httpx").setLevel(logging.WARNING)


class RequestContext(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", extra={"fields": {"request_id": request_id, "path": request.url.path}})
            response = JSONResponse({"detail": "Something went wrong on our side.", "request_id": request_id}, 500)
        elapsed = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["Server-Timing"] = f"app;dur={elapsed:.1f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith(("/api/docs", "/api/redoc")):
            response.headers["Content-Security-Policy"] = CSP
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
            # The platform probes readiness every few seconds; log those only when they fail.
            if request.url.path in QUIET_PATHS and response.status_code < 400:
                return response
            log.info(
                "request",
                extra={
                    "fields": {
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status": response.status_code,
                        "ms": round(elapsed, 1),
                    }
                },
            )
        return response


class RateLimit(BaseHTTPMiddleware):
    """Per-client sliding window on the endpoints worth abusing: sign-in, scoring and case actions."""

    def __init__(self, app, limit: int = 60, window: float = 60.0) -> None:
        super().__init__(app)
        self.limit, self.window = limit, window
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method == "POST":
            client = request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or (
                request.client.host if request.client else "unknown"
            )
            now = time.monotonic()
            hits = self.hits[client]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return JSONResponse(
                    {"detail": "Too many requests. Wait a minute and try again."},
                    429,
                    headers={"Retry-After": str(int(self.window))},
                )
            hits.append(now)
        return await call_next(request)
