from __future__ import annotations

import json
import logging
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from .config import RouterConfig
from .core import DomainAugmentedRouter

log = logging.getLogger(__name__)
router = DomainAugmentedRouter()


def _payload(request):
    try:
        return json.loads(request.scope.get("body") or b"{}")
    except Exception:
        return None


async def health(request):
    return JSONResponse({"status": "ok", "service": "router-v3"})


async def route_message(request):
    body = await request.json()
    q = body.get("query", "")
    if not q:
        return JSONResponse({"error": "Missing 'query'"}, status_code=400)
    try:
        r = router.route(q)
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=503)
    return JSONResponse({"route": r.route, "confidence": r.confidence, "method": r.method, "latency_ms": r.latency_ms})


async def stats(request):
    return JSONResponse({"routes": list(router.route_centroids.keys())})


app = Starlette(routes=[Route("/health", health), Route("/route", route_message, methods=["POST"]), Route("/stats", stats)])
