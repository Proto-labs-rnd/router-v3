"""HTTP API for Router V3.

Provides routing, route management, health, metrics, and stats endpoints.
Includes metrics middleware, rate limiting, and graceful shutdown.
"""

from __future__ import annotations

import json
import logging
import signal
import sys
import time
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route
import contextlib

from .config import RouterConfig
from .core import DomainAugmentedRouter
from .metrics import MetricsCollector, metrics

log = logging.getLogger(__name__)

_router: DomainAugmentedRouter | None = None


def get_router() -> DomainAugmentedRouter:
    """Get or lazily initialize the router singleton."""
    global _router
    if _router is None:
        cfg = RouterConfig.from_env()
        _router = DomainAugmentedRouter(cfg)
        try:
            _router.initialize()
        except Exception as exc:
            log.warning("Embedding init failed, keyword-only mode: %s", exc)
    return _router


# ── Rate limiting (in-memory, per-IP) ───────────────────────────────────────

class _RateLimiter:
    """Simple token-bucket rate limiter per client IP."""

    def __init__(self, max_requests: int = 100, window_seconds: float = 60.0) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._clients: dict[str, list[float]] = {}

    def is_allowed(self, client_id: str) -> bool:
        now = time.time()
        timestamps = self._clients.get(client_id, [])
        # Remove expired entries
        cutoff = now - self._window
        timestamps = [t for t in timestamps if t > cutoff]
        if len(timestamps) >= self._max:
            self._clients[client_id] = timestamps
            return False
        timestamps.append(now)
        self._clients[client_id] = timestamps
        return True

    def reset(self) -> None:
        self._clients.clear()


rate_limiter = _RateLimiter()


# ── Middleware ───────────────────────────────────────────────────────────────


class MetricsMiddleware:
    """ASGI middleware to record request latency and status code."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.time()
        status_code = 0

        async def send_with_status(message: Any) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        await self.app(scope, receive, send_with_status)
        latency_ms = (time.time() - start) * 1000
        path = scope.get("path", "unknown")
        metrics.record(path, latency_ms, status_code)


# ── Response helpers ────────────────────────────────────────────────────────


def _error_response(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message, "status": status}, status_code=status)


def _success_response(data: dict[str, Any], status: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status)


# ── Endpoints ───────────────────────────────────────────────────────────────


async def health(request: Request) -> JSONResponse:
    """Health check — returns 200 if the service is up."""
    router = get_router()
    return _success_response({
        "status": "ok",
        "service": "router-v3",
        "routes": len(router.list_routes()),
        "embedding_available": router._embedding_available,
    })


async def ready(request: Request) -> JSONResponse:
    """Readiness check — returns 200 only if the router is initialized."""
    router = get_router()
    if not router._initialized:
        return _error_response("Router not initialized", 503)
    return _success_response({"status": "ready"})


async def route_message(request: Request) -> JSONResponse:
    """Route a message. Body: {"query": "..."}"""
    # Rate limit
    client = request.client.host if request.client else "unknown"
    if not rate_limiter.is_allowed(client):
        return _error_response("Rate limit exceeded", 429)

    try:
        body = await request.json()
    except Exception:
        return _error_response("Invalid JSON body")

    query = body.get("query", "")
    if not isinstance(query, str) or not query.strip():
        return _error_response("Missing or empty 'query' field")

    # Sanitize query
    query = query.strip()[:2000]

    router = get_router()
    metrics.increment("route_requests")
    try:
        result = router.route(query)
    except ValueError as exc:
        metrics.increment("route_errors")
        return _error_response(str(exc), 400)
    except Exception as exc:
        metrics.increment("route_errors")
        log.error("Routing failed: %s", exc)
        return _error_response(f"Internal routing error: {exc}", 503)

    if result.method == "keyword_only":
        metrics.increment("fallback_routes")

    return _success_response({
        "route": result.route,
        "confidence": result.confidence,
        "method": result.method,
        "latency_ms": result.latency_ms,
        "agent": result.agent,
    })


async def route_batch(request: Request) -> JSONResponse:
    """Route multiple messages. Body: {"queries": ["...", "..."]}"""
    client = request.client.host if request.client else "unknown"
    if not rate_limiter.is_allowed(client):
        return _error_response("Rate limit exceeded", 429)

    try:
        body = await request.json()
    except Exception:
        return _error_response("Invalid JSON body")

    queries = body.get("queries", [])
    if not isinstance(queries, list) or not queries:
        return _error_response("'queries' must be a non-empty list")

    if len(queries) > 100:
        return _error_response("Batch size limited to 100 queries")

    metrics.increment("batch_requests")
    router = get_router()
    results = []
    for q in queries:
        if not isinstance(q, str) or not q.strip():
            results.append({"error": "empty query"})
            continue
        try:
            r = router.route(q.strip()[:2000])
            results.append({
                "query": q,
                "route": r.route,
                "confidence": r.confidence,
                "method": r.method,
                "agent": r.agent,
            })
        except Exception as exc:
            metrics.increment("route_errors")
            results.append({"query": q, "error": str(exc)})

    return _success_response({"results": results, "count": len(results)})


async def list_routes(request: Request) -> JSONResponse:
    """List all configured routes with agent mappings."""
    router = get_router()
    routes = []
    for name in router.list_routes():
        routes.append({
            "name": name,
            "agent": router.config.resolve_agent(name),
            "concepts_count": len(router.config.route_concepts.get(name, [])),
        })
    return _success_response({"routes": routes})


async def add_route(request: Request) -> JSONResponse:
    """Add a new route. Body: {"name": "...", "concepts": ["..."], "agent": "..."}"""
    try:
        body = await request.json()
    except Exception:
        return _error_response("Invalid JSON body")

    name = body.get("name", "").strip()
    concepts = body.get("concepts", [])
    agent = body.get("agent")

    if not name:
        return _error_response("'name' is required")
    if not isinstance(concepts, list) or len(concepts) == 0:
        return _error_response("'concepts' must be a non-empty list of strings")
    # Validate concepts are strings
    if not all(isinstance(c, str) and c.strip() for c in concepts):
        return _error_response("'concepts' must be non-empty strings")

    router = get_router()
    router.add_route(name, [c.strip() for c in concepts], agent)
    return _success_response({"action": "added", "route": name, "agent": agent}, 201)


async def remove_route(request: Request) -> JSONResponse:
    """Remove a route by name."""
    name = request.path_params["name"]
    router = get_router()
    if router.remove_route(name):
        return _success_response({"action": "removed", "route": name})
    return _error_response(f"Route '{name}' not found", 404)


async def stats(request: Request) -> JSONResponse:
    """Show routing stats."""
    router = get_router()
    return _success_response({
        "routes": len(router.list_routes()),
        "embedding_available": router._embedding_available,
        "cache_size": len(router.embedding_cache),
        "initialized": router._initialized,
    })


async def metrics_endpoint(request: Request) -> JSONResponse:
    """Prometheus-style metrics summary."""
    return _success_response(metrics.get_summary())


# ── Startup / Shutdown ──────────────────────────────────────────────────────


def on_startup() -> None:
    """Initialize router on startup."""
    log.info("Router V3 starting up")
    try:
        get_router()
        log.info("Router initialized successfully")
    except Exception as exc:
        log.error("Router initialization failed: %s", exc)


def on_shutdown() -> None:
    """Cleanup on shutdown."""
    log.info("Router V3 shutting down")
    global _router
    if _router is not None:
        # Save cache
        try:
            _router._save_cache()
        except Exception as exc:
            log.warning("Failed to save cache on shutdown: %s", exc)
    _router = None


# ── Lifespan (startup/shutdown) ────────────────────────────────────────────

@contextlib.asynccontextmanager
async def lifespan(app: Starlette):
    """Startup/shutdown lifecycle."""
    on_startup()
    try:
        yield
    finally:
        on_shutdown()


# ── App factory ─────────────────────────────────────────────────────────────

routes = [
    Route("/health", health),
    Route("/ready", ready),
    Route("/route", route_message, methods=["POST"]),
    Route("/route/batch", route_batch, methods=["POST"]),
    Route("/routes", list_routes),
    Route("/routes", add_route, methods=["POST"]),
    Route("/routes/{name}", remove_route, methods=["DELETE"]),
    Route("/stats", stats),
    Route("/metrics", metrics_endpoint),
]

app = Starlette(
    routes=routes,
    middleware=[Middleware(MetricsMiddleware)],
    lifespan=lifespan,
)


def _handle_signal(signum: int, frame: Any) -> None:
    """Graceful shutdown on SIGTERM/SIGINT."""
    log.info("Received signal %s, shutting down", signum)
    sys.exit(0)


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)
