from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from router_v3.config import RouterConfig
from router_v3.core import DomainAugmentedRouter
from router_v3.api import app
from router_v3.testdata import BENCHMARK_CASES


class DummyRouter(DomainAugmentedRouter):
    def get_embedding_sync(self, text: str):
        import numpy as np
        return np.array([1.0, 0.0, 0.0])


@pytest.fixture()
def router(monkeypatch):
    r = DummyRouter(RouterConfig())
    r.initialize = lambda: None
    r._initialized = True
    r.route_centroids = {route: __import__('numpy').array([1.0, 0.0, 0.0]) for route, _ in BENCHMARK_CASES[:1]}
    r.route_examples = {route: [__import__('numpy').array([1.0, 0.0, 0.0])] for route, _ in BENCHMARK_CASES[:1]}
    return r


def test_route_rejects_empty_query(router):
    with pytest.raises(ValueError):
        router.route("")


def test_route_returns_result(router):
    router.route_centroids = {"monitoring": __import__('numpy').array([1.0, 0.0, 0.0]), "ops_request": __import__('numpy').array([0.0, 1.0, 0.0])}
    router.route_examples = {k: [v] for k, v in router.route_centroids.items()}
    result = router.route("Check monitoring dashboard")
    assert result.route in router.route_centroids
    assert result.confidence >= 0


def test_keyword_override_prefers_security(router):
    router.route_centroids = {"security_alert": __import__('numpy').array([1.0, 0.0, 0.0]), "monitoring": __import__('numpy').array([0.0, 1.0, 0.0])}
    router.route_examples = {k: [v] for k, v in router.route_centroids.items()}
    result = router.route("firewall breach")
    assert result.route == "security_alert"


def test_cli_route_json(monkeypatch, tmp_path, capsys):
    from router_v3 import cli
    monkeypatch.setattr(cli, "RouterConfig", lambda: RouterConfig())
    monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: DummyRouter(cfg))
    monkeypatch.setattr(DummyRouter, "route", lambda self, query: type("R", (), {"route":"monitoring","confidence":1.0,"method":"keyword_only","latency_ms":1.2})())
    assert cli.main(["route", "hello", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["route"] == "monitoring"


def test_api_route_and_health():
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    resp = client.post("/route", json={"query": "firewall breach"})
    assert resp.status_code in (200, 503)
