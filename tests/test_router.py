"""Comprehensive tests for Router V3.

Tests cover: core routing, config, CLI, API, route management, edge cases.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from router_v3.config import RouterConfig
from router_v3.core import DomainAugmentedRouter, EmbeddingUnavailable, RoutingResult
from router_v3.api import app, get_router


# ── Fixtures ────────────────────────────────────────────────────────────────

def _make_router() -> DomainAugmentedRouter:
    """Create a router with dummy embeddings that don't call Ollama."""
    cfg = RouterConfig()
    r = DomainAugmentedRouter(cfg)
    r._initialized = True

    # Give each route a unique centroid so routing is deterministic
    dim = 768
    route_names = list(cfg.route_concepts.keys())
    for i, route in enumerate(route_names):
        vec = np.zeros(dim)
        vec[i] = 10.0  # strong signal on unique dimension
        r.route_centroids[route] = vec
        r.route_examples[route] = [vec]

    return r


@pytest.fixture()
def router():
    return _make_router()


@pytest.fixture()
def client():
    return TestClient(app)


# ── Config tests ────────────────────────────────────────────────────────────

class TestConfig:
    def test_defaults_are_valid(self):
        cfg = RouterConfig()
        warnings = cfg.validate()
        assert warnings == []

    def test_from_file_json(self, tmp_path):
        cfg_path = tmp_path / "config.json"
        cfg_path.write_text(json.dumps({"ollama_url": "http://custom:11434", "timeout_seconds": 5.0}))
        cfg = RouterConfig.from_file(cfg_path)
        assert cfg.ollama_url == "http://custom:11434"
        assert cfg.timeout_seconds == 5.0

    def test_from_file_yaml(self, tmp_path):
        cfg_path = tmp_path / "config.yaml"
        cfg_path.write_text("ollama_url: http://yaml:11434\ntimeout_seconds: 10.0\n")
        cfg = RouterConfig.from_file(cfg_path)
        assert cfg.ollama_url == "http://yaml:11434"

    def test_merge_extends_routes(self):
        cfg = RouterConfig()
        cfg = cfg.merge({"route_concepts": {"new_route": ["concept1", "concept2"]}})
        assert "new_route" in cfg.route_concepts
        assert "monitoring" in cfg.route_concepts  # defaults preserved

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv("ROUTER_V3_OLLAMA_URL", "http://env:11434")
        cfg = RouterConfig.from_env()
        assert cfg.ollama_url == "http://env:11434"

    def test_resolve_agent(self):
        cfg = RouterConfig()
        assert cfg.resolve_agent("monitoring") == "orion"
        assert cfg.resolve_agent("nonexistent") is None

    def test_validate_warnings(self):
        cfg = RouterConfig()
        cfg.blend_centroid = 0.5
        cfg.blend_embedding = 0.5
        cfg.blend_keyword = 0.5
        warnings = cfg.validate()
        assert any("1.5" in w for w in warnings)

    def test_from_file_none(self):
        cfg = RouterConfig.from_file(None)
        assert cfg.ollama_url == "http://localhost:11434"

    def test_merge_unknown_key(self):
        cfg = RouterConfig()
        cfg = cfg.merge({"unknown_key": "value"})
        assert not hasattr(cfg, "unknown_key")


# ── Core routing tests ─────────────────────────────────────────────────────

class TestCoreRouting:
    def test_rejects_empty_query(self, router):
        with pytest.raises(ValueError, match="must not be empty"):
            router.route("")

    def test_rejects_whitespace_query(self, router):
        with pytest.raises(ValueError):
            router.route("   ")

    def test_returns_routing_result(self, router):
        result = router.route("Check monitoring dashboard")
        assert isinstance(result, RoutingResult)
        assert result.route
        assert result.confidence >= 0
        assert result.method
        assert result.latency_ms >= 0

    def test_keyword_override_security(self, router):
        result = router.route("firewall breach detected")
        assert result.route == "security_alert"

    def test_keyword_override_monitoring(self, router):
        result = router.route("grafana prometheus dashboard")
        assert result.route == "monitoring"

    def test_french_normalization(self, router):
        result = router.route("Redémarre le container")
        assert result.route == "ops_request"

    def test_action_verb_deploy(self, router):
        result = router.route("Deploy the new stack")
        assert result.route == "ops_request"

    def test_max_query_length_respected(self, router):
        long_query = "a" * 1000
        result = router.route(long_query)
        assert result.route  # doesn't crash

    def test_agent_resolved_in_result(self, router):
        result = router.route("Check monitoring dashboard")
        assert result.agent is not None

    def test_expand_query(self, router):
        expanded = router.expand_query("check docker containers")
        assert "container" in expanded.lower() or "docker" in expanded.lower()

    def test_normalize_french(self, router):
        assert "deploy" in router.normalize_french("déploie le service")


# ── Route management tests ─────────────────────────────────────────────────

class TestRouteManagement:
    def test_add_route(self, router):
        router.add_route("custom", ["custom concept one", "custom concept two"], agent="bot")
        assert "custom" in router.list_routes()
        assert router.config.resolve_agent("custom") == "bot"

    def test_remove_route(self, router):
        router.remove_route("monitoring")
        assert "monitoring" not in router.list_routes()

    def test_remove_nonexistent_route(self, router):
        assert router.remove_route("nonexistent") is False

    def test_list_routes(self, router):
        routes = router.list_routes()
        assert len(routes) > 0
        assert "monitoring" in routes


# ── API tests ───────────────────────────────────────────────────────────────

class TestAPI:
    def test_health(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["service"] == "router-v3"

    def test_route_message(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/route", json={"query": "firewall breach"})
        assert resp.status_code == 200
        data = resp.json()
        assert "route" in data
        assert "confidence" in data
        assert "method" in data

    def test_route_missing_query(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/route", json={})
        assert resp.status_code == 400

    def test_route_empty_query(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/route", json={"query": ""})
        assert resp.status_code == 400

    def test_route_invalid_json(self, client):
        resp = client.post("/route", content=b"not json", headers={"content-type": "application/json"})
        assert resp.status_code == 400

    def test_route_batch(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/route/batch", json={"queries": ["grafana dashboard", "firewall"]})
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 2

    def test_route_batch_empty(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/route/batch", json={"queries": []})
        assert resp.status_code == 400

    def test_route_batch_too_large(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/route/batch", json={"queries": ["q"] * 101})
        assert resp.status_code == 400

    def test_list_routes(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.get("/routes")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["routes"]) > 0

    def test_add_route(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/routes", json={"name": "test_route", "concepts": ["test concept"], "agent": "bot"})
        assert resp.status_code == 201

    def test_add_route_no_name(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.post("/routes", json={"concepts": ["test"]})
        assert resp.status_code == 400

    def test_remove_route(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.delete("/routes/monitoring")
        assert resp.status_code == 200

    def test_remove_nonexistent_route(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.delete("/routes/nonexistent")
        assert resp.status_code == 404

    def test_stats(self, client, monkeypatch):
        monkeypatch.setattr("router_v3.api.get_router", lambda: _make_router())
        resp = client.get("/stats")
        assert resp.status_code == 200
        assert "routes" in resp.json()


# ── CLI tests ───────────────────────────────────────────────────────────────

class TestCLI:
    def test_route_json(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["route", "hello", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert "route" in out
        assert "confidence" in out

    def test_route_verbose(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["route", "hello", "-v"])
        out = capsys.readouterr().out
        assert out.strip()

    def test_routes_command(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["routes"])
        out = capsys.readouterr().out
        assert "monitoring" in out

    def test_status_command(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["status"])
        out = capsys.readouterr().out
        assert "Ollama" in out

    def test_benchmark_command(self, monkeypatch, capsys):
        from router_v3 import cli
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        ret = cli.main(["benchmark"])
        assert ret in (0, 1)  # 0=100%, 1=some failures

    def test_config_flag(self, monkeypatch, tmp_path, capsys):
        from router_v3 import cli
        cfg_path = tmp_path / "test.json"
        cfg_path.write_text(json.dumps({"ollama_url": "http://test:11434"}))
        monkeypatch.setattr(cli, "DomainAugmentedRouter", lambda cfg: _make_router())
        cli.main(["--config", str(cfg_path), "status", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert out["ollama_url"] == "http://test:11434"


# ── Embedding fallback test ─────────────────────────────────────────────────

class TestFallback:
    def test_keyword_only_fallback(self, monkeypatch):
        """When embeddings fail, router falls back to keyword-only mode."""
        router = DomainAugmentedRouter(RouterConfig())
        router._initialized = True
        # Don't set centroids — force the embedding path to fail

        def bad_embed(text):
            raise EmbeddingUnavailable("Ollama down")

        monkeypatch.setattr(router, "get_embedding_sync", bad_embed)
        result = router.route("firewall breach detected")
        assert result.method == "keyword_only"
        assert result.route == "security_alert"
