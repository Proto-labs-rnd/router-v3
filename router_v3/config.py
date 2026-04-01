"""Configuration for Router V3.

Supports layered config: defaults → YAML file → environment variables → CLI overrides.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_DEFAULT_ROUTES: dict[str, list[str]] = {
    "monitoring": [
        "monitoring dashboard metrics alerts grafana prometheus",
        "service health check uptime ping observability",
        "surveille les services monitoring alertes",
        "check service status health availability",
        "watch observe metrics performance graphs",
        "system performance monitoring cpu memory disk",
        "alert notification monitoring threshold",
    ],
    "security_alert": [
        "security alert vulnerability breach intrusion",
        "firewall block suspicious activity threat",
        "ssl certificate expired tls security",
        "fail2ban ban intrusion attempt ssh brute force",
        "trivy vulnerability scan container security",
        "security hardening audit compliance",
        "alerte sécurité intrusion vulnérabilité",
    ],
    "dev_request": [
        "develop code feature build implement",
        "debug fix bug error crash issue",
        "test unit integration validation benchmark",
        "git commit push merge branch repository",
        "api endpoint route handler middleware",
        "script automation tooling bash python",
        "développe code feature implémente",
    ],
    "ops_request": [
        "deploy service container docker stack",
        "restart reload service configuration update",
        "backup restore data persistence volume",
        "scale resources capacity load balance",
        "migration transfer move reconfigure",
        "install setup configure provision",
        "déploie installe configure service",
    ],
    "research_query": [
        "research documentation best practice guide",
        "how to tutorial explain learn understand",
        "compare evaluate benchmark alternative",
        "veille technology news update trend",
        "documentation reference manual specification",
        "recherche documentation guide tutoriel",
        "explain how works architecture design",
    ],
    "experiment_request": [
        "experiment test prototype proof of concept",
        "try attempt explore investigate novel",
        "benchmark measure evaluate performance",
        "poc mvp prototype validation testing",
        "sandbox playground isolated environment",
        "expérimente teste prototype validation",
        "innovate research explore new approach",
    ],
    "infrastructure_health": [
        "infrastructure server network dns dhcp",
        "hardware cpu memory disk temperature",
        "docker container status running stopped",
        "network connectivity ping latency bandwidth",
        "resource usage capacity planning",
        "rpi raspberry pi arm cortex sbc",
        "infrastructure réseau matériel performance",
    ],
    "agent_communication": [
        "agent message route handler bus mesh",
        "send message notify broadcast dispatch",
        "inter-agent communication protocol mesh",
        "agent identity skill capability routing",
        "message bus sqlite queue delivery",
        "agent message communication inter-agent",
        "route dispatch message handler queue",
    ],
}

_DEFAULT_KEYWORD_OVERRIDES: dict[str, list[str]] = {
    "monitoring": ["grafana", "prometheus", "alertmanager", "dashboard", "surveille"],
    "security_alert": ["firewall", "fail2ban", "trivy", "vulnerability",
                       "intrusion", "breach", "ssl", "tls", "certbot"],
    "dev_request": ["debug", "bug", "git", "commit", "api endpoint",
                    "feature request", "développe", "implémente", "code review"],
    "ops_request": ["déploie", "redémarre", "backup",
                    "sauvegarde", "restore", "restaure", "migration"],
    "research_query": ["how to", "explain", "documentation",
                       "guide", "tutorial", "compare", "veille", "tutoriel", "best practice"],
    "experiment_request": ["experiment", "expérimente", "poc",
                          "prototype", "sandbox", "essaie"],
    "infrastructure_health": ["cpu", "memory",
                              "disk", "temperature", "rpi",
                              "latency", "bandwidth"],
    "agent_communication": ["message bus", "mesh", "handler",
                           "dispatch", "broadcast"],
}

_DEFAULT_AGENT_MAP: dict[str, str] = {
    "monitoring": "orion",
    "security_alert": "aegis",
    "dev_request": "tachikoma",
    "ops_request": "orion",
    "research_query": "specter",
    "experiment_request": "proto",
    "infrastructure_health": "orion",
    "agent_communication": "tachikoma",
}


@dataclass
class RouterConfig:
    """Router configuration with sensible defaults for a homelab."""

    ollama_url: str = "http://localhost:11434"
    embed_model: str = "nomic-embed-text"
    cache_file: Path = Path.home() / ".cache" / "router-v3" / "embeddings.json"
    timeout_seconds: float = 15.0
    blend_embedding: float = 0.4
    blend_centroid: float = 0.3
    blend_keyword: float = 0.3
    keyword_threshold: float = 0.3
    max_query_length: int = 500
    route_concepts: dict[str, list[str]] = field(default_factory=lambda: _DEFAULT_ROUTES.copy())
    keyword_overrides: dict[str, list[str]] = field(default_factory=lambda: _DEFAULT_KEYWORD_OVERRIDES.copy())
    route_agent_map: dict[str, str] = field(default_factory=lambda: _DEFAULT_AGENT_MAP.copy())
    homelab_vocab: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_file(cls, path: str | Path | None) -> RouterConfig:
        """Load config from a JSON or YAML file."""
        cfg = cls()
        if not path:
            return cfg
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        if path.suffix in (".yaml", ".yml"):
            try:
                import yaml
                data = yaml.safe_load(text)
            except ImportError:
                raise ImportError("PyYAML required for YAML config. Install with: pip install pyyaml")
        else:
            data = json.loads(text)
        return cfg.merge(data)

    def merge(self, data: dict[str, Any]) -> RouterConfig:
        """Merge a dict into this config, returning a new instance."""
        import copy
        out = copy.deepcopy(self)
        for key, value in data.items():
            if not hasattr(out, key):
                log.warning("Unknown config key: %s", key)
                continue
            if key == "cache_file" and isinstance(value, str):
                value = Path(value)
            if key == "route_concepts" and isinstance(value, dict):
                out.route_concepts = {**out.route_concepts, **value}
            elif key == "keyword_overrides" and isinstance(value, dict):
                out.keyword_overrides = {**out.keyword_overrides, **value}
            elif key == "route_agent_map" and isinstance(value, dict):
                out.route_agent_map = {**out.route_agent_map, **value}
            elif key == "homelab_vocab" and isinstance(value, dict):
                out.homelab_vocab = {**out.homelab_vocab, **value}
            else:
                setattr(out, key, value)
        return out

    @classmethod
    def from_env(cls) -> RouterConfig:
        """Create config from environment variables."""
        cfg = cls()
        if v := os.getenv("ROUTER_V3_OLLAMA_URL"):
            cfg.ollama_url = v
        if v := os.getenv("ROUTER_V3_EMBED_MODEL"):
            cfg.embed_model = v
        if v := os.getenv("ROUTER_V3_CACHE_FILE"):
            cfg.cache_file = Path(v)
        if v := os.getenv("ROUTER_V3_TIMEOUT"):
            cfg.timeout_seconds = float(v)
        if v := os.getenv("ROUTER_V3_MAX_QUERY_LENGTH"):
            cfg.max_query_length = int(v)
        if v := os.getenv("ROUTER_V3_CONFIG"):
            return cls.from_file(v)
        return cfg

    def resolve_agent(self, route: str) -> str | None:
        """Return the agent mapped to a route, or None."""
        return self.route_agent_map.get(route)

    def validate(self) -> list[str]:
        """Validate config, return list of warnings (empty = OK)."""
        warnings: list[str] = []
        if not self.route_concepts:
            warnings.append("No route concepts defined — routing will fail")
        for route, concepts in self.route_concepts.items():
            if not concepts:
                warnings.append(f"Route '{route}' has no concepts")
        if self.blend_centroid + self.blend_embedding + self.blend_keyword != 1.0:
            warnings.append(
                f"Blend weights sum to {self.blend_centroid + self.blend_embedding + self.blend_keyword:.2f}, expected 1.0"
            )
        if self.timeout_seconds < 1:
            warnings.append("Timeout < 1s may be too aggressive for embedding calls")
        return warnings
