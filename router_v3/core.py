"""Core routing logic for Router V3.

Domain-Augmented Embeddings Router with graceful fallback to keyword-only mode.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from .config import RouterConfig

log = logging.getLogger(__name__)

_DEFAULT_VOCAB: dict[str, str] = {
    "docker": "container orchestration deployment",
    "monitoring": "monitoring observability metrics alerts",
    "security": "security hardening firewall vulnerability",
    "deploy": "deployment service launch container",
    "backup": "backup restore data persistence",
    "mcp": "model context protocol ai tools integration",
    "agent": "ai agent autonomous assistant",
    "route": "message routing agent dispatch",
    "message": "agent message communication bus",
    "cron": "scheduled task cron job automation",
}


@dataclass
class RoutingResult:
    """Result of a routing decision."""

    route: str
    confidence: float
    scores: Dict[str, float]
    method: str  # "embedding" | "keyword_only" | "keyword_override" | "action_verb"
    latency_ms: float
    agent: str | None = None


class EmbeddingUnavailable(RuntimeError):
    """Raised when the embedding service is not reachable."""


class DomainAugmentedRouter:
    """V3 Router with domain-augmented embeddings and graceful fallback."""

    def __init__(self, config: RouterConfig | None = None):
        self.config = config or RouterConfig()
        self.embedding_cache = self._load_cache()
        self.route_centroids: Dict[str, np.ndarray] = {}
        self.route_examples: Dict[str, List[np.ndarray]] = {}
        self._initialized = False
        self._embedding_available: Optional[bool] = None
        self._vocab = self.config.homelab_vocab or _DEFAULT_VOCAB

    # ── Cache management ────────────────────────────────────────────────────

    def _load_cache(self) -> Dict[str, List[float]]:
        try:
            return json.loads(self.config.cache_file.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_cache(self) -> None:
        try:
            self.config.cache_file.parent.mkdir(parents=True, exist_ok=True)
            self.config.cache_file.write_text(
                json.dumps(self.embedding_cache), encoding="utf-8"
            )
        except OSError as exc:
            log.warning("Failed to save embedding cache: %s", exc)

    def _cache_key(self, text: str) -> str:
        return hashlib.md5(text.encode()).hexdigest()

    # ── Embedding ───────────────────────────────────────────────────────────

    def _remote_embedding(self, text: str) -> np.ndarray:
        data = json.dumps(
            {"model": self.config.embed_model, "input": text}
        ).encode()
        req = urllib.request.Request(
            f"{self.config.ollama_url}/api/embed",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
            payload = json.loads(resp.read().decode())
        return np.array(payload["embeddings"][0], dtype=float)

    def get_embedding_sync(self, text: str) -> np.ndarray:
        """Get embedding, using cache when available. Raises EmbeddingUnavailable on failure."""
        key = self._cache_key(text)
        if key in self.embedding_cache:
            return np.array(self.embedding_cache[key], dtype=float)
        try:
            emb = self._remote_embedding(text)
            self.embedding_cache[key] = emb.tolist()
            self._save_cache()
            self._embedding_available = True
            return emb
        except Exception as exc:
            self._embedding_available = False
            raise EmbeddingUnavailable(str(exc)) from exc

    # ── Query processing ────────────────────────────────────────────────────

    def expand_query(self, query: str) -> str:
        """Expand query with domain vocabulary."""
        out = query.lower()
        extra = [v for k, v in self._vocab.items() if k in out]
        return query + (" " + " ".join(extra) if extra else "")

    def normalize_french(self, query: str) -> str:
        """Normalize French action verbs to English equivalents."""
        q = query.lower().strip()
        for pattern, repl in [
            (r"^déploie\b", "deploy"),
            (r"^installe\b", "install"),
            (r"^configure\b", "configure"),
            (r"^redémarre\b", "restart"),
            (r"^sauvegarde\b", "backup"),
            (r"^restaure\b", "restore"),
            (r"^sécurise\b", "secure"),
            (r"^surveille\b", "monitoring"),
        ]:
            q = re.sub(pattern, repl, q)
        return q

    def keyword_check(self, query: str) -> Optional[Tuple[str, float]]:
        """Check for strong keyword matches. Returns (route, boost) or None."""
        q = query.lower()
        scored: dict[str, float] = {}
        for route, keys in self.config.keyword_overrides.items():
            score = sum(len(k.split()) * 0.3 for k in keys if k in q)
            if score > 0:
                scored[route] = min(score, 1.0)
        if not scored:
            return None
        route = max(scored, key=scored.get)
        return (route, scored[route]) if scored[route] >= self.config.keyword_threshold else None

    def detect_action_verb(self, query: str) -> Optional[str]:
        """Detect action verbs that override topic-based routing."""
        q = query.lower()
        if re.match(
            r"^(deploy|déploie|install|installe|configure|restart|redémarre|backup|sauvegarde|restore|restaure)\b",
            q,
        ):
            return "ops_request"
        if re.match(r"^(benchmark|test|expérimente|prototype)\b", q):
            return "experiment_request"
        return None

    # ── Initialization ──────────────────────────────────────────────────────

    def initialize(self) -> None:
        """Pre-compute route centroids from config-driven concepts."""
        if self._initialized:
            return
        for route, concepts in self.config.route_concepts.items():
            embs = [self.get_embedding_sync(c) for c in concepts]
            self.route_examples[route] = embs
            self.route_centroids[route] = np.mean(embs, axis=0)
        self._initialized = True

    # ── Routing ─────────────────────────────────────────────────────────────

    def _lexical_score(self, query: str, route: str) -> float:
        """Fallback lexical scoring when embeddings are unavailable."""
        concepts = self.config.route_concepts.get(route, [])
        text = " ".join(concepts).lower()
        q = set(re.findall(r"[a-zA-Zà-ÿ]+", query.lower()))
        t = set(re.findall(r"[a-zA-Zà-ÿ]+", text))
        return len(q & t) / max(len(q | t), 1)

    def route(self, query: str) -> RoutingResult:
        """Route a query to the best matching route."""
        start = time.time()

        if not query or not query.strip():
            raise ValueError("query must not be empty")

        query = query[: self.config.max_query_length]
        normalized = self.normalize_french(query)
        action_route = self.detect_action_verb(query)
        kw = self.keyword_check(normalized)

        try:
            if not self._initialized:
                self.initialize()
            expanded = self.expand_query(normalized)
            qemb = self.get_embedding_sync(expanded)
            scores: dict[str, float] = {}
            for route, centroid in self.route_centroids.items():
                centroid_score = float(
                    np.dot(qemb, centroid)
                    / (np.linalg.norm(qemb) * np.linalg.norm(centroid))
                )
                max_score = max(
                    float(
                        np.dot(qemb, e)
                        / (np.linalg.norm(qemb) * np.linalg.norm(e))
                    )
                    for e in self.route_examples[route]
                )
                kw_score = kw[1] if kw and kw[0] == route else 0.0
                action_boost = 0.5 if action_route == route else 0.0
                scores[route] = (
                    centroid_score * self.config.blend_centroid
                    + max_score * self.config.blend_embedding
                    + kw_score * self.config.blend_keyword
                    + action_boost
                )
            method = "embedding"
        except EmbeddingUnavailable:
            scores = {
                route: self._lexical_score(normalized, route)
                + (kw[1] if kw and kw[0] == route else 0.0)
                + (0.5 if action_route == route else 0.0)
                for route in self.config.route_concepts
            }
            method = "keyword_only"

        best_route = max(scores, key=scores.get)

        if kw and kw[0] == best_route and kw[1] >= 0.5:
            method = "keyword_override" if method != "keyword_only" else method
        elif action_route == best_route:
            method = "action_verb" if method != "keyword_only" else method

        agent = self.config.resolve_agent(best_route)
        return RoutingResult(
            best_route,
            round(scores[best_route], 4),
            scores,
            method,
            round((time.time() - start) * 1000, 2),
            agent=agent,
        )

    # ── Route management ────────────────────────────────────────────────────

    def add_route(self, name: str, concepts: list[str], agent: str | None = None) -> None:
        """Add a new route at runtime. Requires re-initialization for embeddings."""
        self.config.route_concepts[name] = concepts
        if agent:
            self.config.route_agent_map[name] = agent
        self._initialized = False
        self.route_centroids.pop(name, None)
        self.route_examples.pop(name, None)

    def remove_route(self, name: str) -> bool:
        """Remove a route at runtime. Returns True if it existed."""
        existed = name in self.config.route_concepts
        self.config.route_concepts.pop(name, None)
        self.config.keyword_overrides.pop(name, None)
        self.config.route_agent_map.pop(name, None)
        self.route_centroids.pop(name, None)
        self.route_examples.pop(name, None)
        return existed

    def list_routes(self) -> list[str]:
        """List all configured route names."""
        return list(self.config.route_concepts.keys())


def load_config(path: str | Path | None = None) -> RouterConfig:
    """Load config from file or environment."""
    cfg = RouterConfig.from_env()
    if path:
        cfg = cfg.merge(json.loads(Path(path).read_text(encoding="utf-8")))
    return cfg
