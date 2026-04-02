"""Tests for metrics, rate limiting, middleware, and edge cases."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from router_v3.config import RouterConfig
from router_v3.core import DomainAugmentedRouter
from router_v3.metrics import MetricsCollector, metrics
from router_v3.api import app, get_router, rate_limiter, _RateLimiter


def _make_router() -> DomainAugmentedRouter:
    """Create a router with deterministic centroids."""
    import numpy as np
    cfg = RouterConfig()
    r = DomainAugmentedRouter(cfg)
    r._initialized = True
    dim = 768
    for i, route in enumerate(cfg.route_concepts):
        vec = np.zeros(dim)
        vec[i] = 10.0
        r.route_centroids[route] = vec
        r.route_examples[route] = [vec]
    return r


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


# ── Metrics tests ───────────────────────────────────────────────────────────

class TestMetrics:
    def test_record_and_summary(self):
        m = MetricsCollector()
        m.record("/route", 10.5, 200)
        m.record("/route", 20.0, 200)
        m.record("/route", 50.0, 400)
        summary = m.get_summary()
        assert summary["total_requests"] == 3
        assert summary["error_count"] == 1
        assert summary["latency"]["p50"] > 0

    def test_empty_summary(self):
        m = MetricsCollector()
        summary = m.get_summary()
        assert summary["total_requests"] == 0
        assert summary["latency"] is None

    def test_counter_increment(self):
        m = MetricsCollector()
        m.increment("route_requests")
        m.increment("route_requests", 3)
        summary = m.get_summary()
        assert summary["counters"]["route_requests"] == 4

    def test_max_history_trim(self):
        m = MetricsCollector(max_history=5)
        for i in range(10):
            m.record("/route", float(i), 200)
        summary = m.get_summary()
        assert summary["total_requests"] == 5

    def test_metrics_endpoint(self):
        client = TestClient(app)
        resp = client.get("/metrics")
        assert resp.status_code == 200
        data = resp.json()
        assert "total_requests" in data


# ── Rate limiter tests ─────────────────────────────────────────────────────

class TestRateLimiter:
    def test_allows_under_limit(self):
        rl = _RateLimiter(max_requests=3, window_seconds=60)
        assert rl.is_allowed("client1")
        assert rl.is_allowed("client1")
        assert rl.is_allowed("client1")

    def test_blocks_over_limit(self):
        rl = _RateLimiter(max_requests=2, window_seconds=60)
        rl.is_allowed("client1")
        rl.is_allowed("client1")
        assert not rl.is_allowed("client1")

    def test_per_client_isolation(self):
        rl = _RateLimiter(max_requests=1, window_seconds=60)
        assert rl.is_allowed("client1")
        assert rl.is_allowed("client2")
        assert not rl.is_allowed("client1")

    def test_reset(self):
        rl = _RateLimiter(max_requests=1, window_seconds=60)
        rl.is_allowed("client1")
        rl.reset()
        assert rl.is_allowed("client1")

    def test_rate_limit_429(self, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        rl = _RateLimiter(max_requests=2, window_seconds=60)
        monkeypatch.setattr("router_v3.api.rate_limiter", rl)
        client = TestClient(app)
        # Two allowed
        client.post("/route", json={"query": "test"})
        client.post("/route", json={"query": "test"})
        # Third blocked
        resp = client.post("/route", json={"query": "test"})
        assert resp.status_code == 429


# ── Readiness endpoint ─────────────────────────────────────────────────────

class TestReadiness:
    def test_ready_when_initialized(self, monkeypatch):
        r = _make_router()
        monkeypatch.setattr("router_v3.api.get_router", lambda: r)
        client = TestClient(app)
        resp = client.get("/ready")
        assert resp.status_code == 200

    def test_not_ready_when_uninit(self, monkeypatch):
        r = _make_router()
        r._initialized = False
        monkeypatch.setattr("router_v3.api.get_router", lambda: r)
        client = TestClient(app)
        resp = client.get("/ready")
        assert resp.status_code == 503


# ── Input sanitization edge cases ──────────────────────────────────────────

class TestInputSanitization:
    def test_non_string_query_rejected(self, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        client = TestClient(app)
        resp = client.post("/route", json={"query": 123})
        assert resp.status_code == 400

    def test_very_long_query_truncated(self, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        client = TestClient(app)
        resp = client.post("/route", json={"query": "a" * 5000})
        assert resp.status_code == 200

    def test_batch_with_non_string_item(self, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        client = TestClient(app)
        resp = client.post("/route/batch", json={"queries": [123, "grafana"]})
        assert resp.status_code == 200
        data = resp.json()
        assert data["results"][0]["error"] == "empty query"

    def test_add_route_empty_concept_string(self, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        client = TestClient(app)
        resp = client.post("/routes", json={"name": "bad", "concepts": [""]})
        assert resp.status_code == 400


# ── Core edge cases ────────────────────────────────────────────────────────

class TestCoreEdgeCases:
    def test_route_with_special_chars(self):
        router = _make_router()
        result = router.route("Check <script>alert('xss')</script>")
        assert result.route

    def test_route_unicode(self):
        router = _make_router()
        result = router.route("监控仪表板检查")
        assert result.route

    def test_route_newlines(self):
        router = _make_router()
        result = router.route("deploy\ncontainer")
        assert result.route

    def test_detect_action_verb_experiment(self):
        router = _make_router()
        assert router.detect_action_verb("benchmark the model") == "experiment_request"
        assert router.detect_action_verb("prototype a new approach") == "experiment_request"

    def test_keyword_check_no_match(self):
        router = _make_router()
        assert router.keyword_check("random unrelated text") is None

    def test_cache_key_deterministic(self):
        router = _make_router()
        k1 = router._cache_key("hello")
        k2 = router._cache_key("hello")
        assert k1 == k2

    def test_save_cache_creates_dir(self, tmp_path, monkeypatch):
        cfg = RouterConfig(cache_file=tmp_path / "sub" / "cache.json")
        router = DomainAugmentedRouter(cfg)
        router.embedding_cache["test"] = [1.0, 2.0]
        router._save_cache()
        assert cfg.cache_file.exists()

    def test_load_cache_missing_file(self, tmp_path):
        cfg = RouterConfig(cache_file=tmp_path / "missing.json")
        router = DomainAugmentedRouter(cfg)
        assert router.embedding_cache == {}

    def test_initialize_idempotent(self):
        router = _make_router()
        router.initialize()  # already initialized, should be no-op

    def test_config_env_config_file(self, monkeypatch, tmp_path):
        cfg_path = tmp_path / "env_config.json"
        cfg_path.write_text(json.dumps({"timeout_seconds": 99}))
        monkeypatch.setenv("ROUTER_V3_CONFIG", str(cfg_path))
        cfg = RouterConfig.from_env()
        assert cfg.timeout_seconds == 99


# ── CLI additional tests ───────────────────────────────────────────────────

class TestCLIAdditional:
    def test_routes_json(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["routes", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert "routes" in out
        assert len(out["routes"]) > 0

    def test_status_json(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["status", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert "routes" in out

    def test_benchmark_json(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["benchmark", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert "accuracy" in out

    def test_log_level_flag(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["--log-level", "DEBUG", "status"])
        out = capsys.readouterr().out
        assert "Ollama" in out


# ── Middleware integration ─────────────────────────────────────────────────

class TestMiddleware:
    def test_metrics_recorded_on_route(self, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        # Reset metrics
        from router_v3.metrics import MetricsCollector
        fresh_metrics = MetricsCollector()
        monkeypatch.setattr("router_v3.api.metrics", fresh_metrics)

        client = TestClient(app)
        client.post("/route", json={"query": "firewall breach"})
        summary = fresh_metrics.get_summary()
        assert summary["total_requests"] >= 1

    def test_health_endpoint_tracked(self, monkeypatch):
        from router_v3.metrics import MetricsCollector
        fresh_metrics = MetricsCollector()
        monkeypatch.setattr("router_v3.api.metrics", fresh_metrics)

        client = TestClient(app)
        client.get("/health")
        assert fresh_metrics.get_summary()["total_requests"] >= 1
