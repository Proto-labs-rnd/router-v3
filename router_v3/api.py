"""HTTP API for Router V3.

Provides routing, route management, health, and stats endpoints.
"""

from __future__ import annotations

import json
import logging
import signal
import sys
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .config import RouterConfig
from .core import DomainAugmentedRouter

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


def _error_response(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message, "status": status}, status_code=status)


def _success_response(data: dict[str, Any], status: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status)


# ── Endpoints ───────────────────────────────────────────────────────────────


async def health(request: Request) -> JSONResponse:
    """Health check — always returns 200 if the service is up."""
    router = get_router()
    return _success_response({
        "status": "ok",
        "service": "router-v3",
        "routes": len(router.list_routes()),
        "embedding_available": router._embedding_available,
    })


async def route_message(request: Request) -> JSONResponse:
    """Route a message. Body: {"query": "..."}"""
    try:
        body = await request.json()
    except Exception:
        return _error_response("Invalid JSON body")

    query = body.get("query", "")
    if not query or not query.strip():
        return _error_response("Missing or empty 'query' field")

    router = get_router()
    try:
        result = router.route(query)
    except ValueError as exc:
        return _error_response(str(exc), 400)
    except Exception as exc:
        log.error("Routing failed: %s", exc)
        return _error_response(f"Internal routing error: {exc}", 503)

    return _success_response({
        "route": result.route,
        "confidence": result.confidence,
        "method": result.method,
        "latency_ms": result.latency_ms,
        "agent": result.agent,
    })


async def route_batch(request: Request) -> JSONResponse:
    """Route multiple messages. Body: {"queries": ["...", "..."]}"""
    try:
        body = await request.json()
    except Exception:
        return _error_response("Invalid JSON body")

    queries = body.get("queries", [])
    if not isinstance(queries, list) or not queries:
        return _error_response("'queries' must be a non-empty list")

    if len(queries) > 100:
        return _error_response("Batch size limited to 100 queries")

    router = get_router()
    results = []
    for q in queries:
        if not q or not q.strip():
            results.append({"error": "empty query"})
            continue
        try:
            r = router.route(q)
            results.append({
                "query": q,
                "route": r.route,
                "confidence": r.confidence,
                "method": r.method,
                "agent": r.agent,
            })
        except Exception as exc:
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

    router = get_router()
    router.add_route(name, concepts, agent)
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


# ── App factory ─────────────────────────────────────────────────────────────

routes = [
    Route("/health", health),
    Route("/route", route_message, methods=["POST"]),
    Route("/route/batch", route_batch, methods=["POST"]),
    Route("/routes", list_routes),
    Route("/routes", add_route, methods=["POST"]),
    Route("/routes/{name}", remove_route, methods=["DELETE"]),
    Route("/stats", stats),
]

app = Starlette(routes=routes)


def _handle_signal(signum: int, frame: Any) -> None:
    """Graceful shutdown on SIGTERM/SIGINT."""
    log.info("Received signal %s, shutting down", signum)
    sys.exit(0)


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)
