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

ROUTE_CONCEPTS = {
    "monitoring": ["monitoring dashboard metrics alerts grafana prometheus", "service health check uptime ping observability", "surveille les services monitoring alertes"],
    "security_alert": ["security alert vulnerability breach intrusion", "firewall block suspicious activity threat", "ssl certificate expired tls security"],
    "dev_request": ["develop code feature build implement", "debug fix bug error crash issue", "api endpoint route handler middleware"],
    "ops_request": ["deploy service container docker stack", "restart reload service configuration update", "backup restore data persistence volume"],
    "research_query": ["research documentation best practice guide", "how to tutorial explain learn understand", "compare evaluate benchmark alternative"],
    "experiment_request": ["experiment test prototype proof of concept", "try attempt explore investigate novel", "sandbox playground isolated environment"],
    "infrastructure_health": ["infrastructure server network dns dhcp", "hardware cpu memory disk temperature", "docker container status running stopped"],
    "agent_communication": ["agent message route handler bus mesh", "send message notify broadcast dispatch", "inter-agent communication protocol mesh"],
}

HOMELAB_VOCAB = {"docker": "container orchestration deployment", "monitoring": "monitoring observability metrics alerts", "security": "security hardening firewall vulnerability", "deploy": "deployment service launch container", "backup": "backup restore data persistence", "mcp": "model context protocol ai tools integration", "agent": "ai agent autonomous assistant", "route": "message routing agent dispatch", "message": "agent message communication bus", "cron": "scheduled task cron job automation"}
KEYWORD_OVERRIDES = {"monitoring": ["grafana", "prometheus", "dashboard"], "security_alert": ["firewall", "trivy", "ssl", "tls"], "dev_request": ["debug", "bug", "api endpoint", "code review"], "ops_request": ["deploy", "backup", "restaure", "redémarre"], "research_query": ["how to", "explain", "tutorial", "compare"], "experiment_request": ["prototype", "benchmark", "sandbox", "poc"], "infrastructure_health": ["cpu", "memory", "disk", "temperature"], "agent_communication": ["message bus", "dispatch", "broadcast"]}

@dataclass(slots=True)
class RoutingResult:
    route: str
    confidence: float
    scores: Dict[str, float]
    method: str
    latency_ms: float

class EmbeddingUnavailable(RuntimeError):
    pass

class DomainAugmentedRouter:
    def __init__(self, config: RouterConfig | None = None):
        self.config = config or RouterConfig()
        self.embedding_cache = self._load_cache()
        self.route_centroids: Dict[str, np.ndarray] = {}
        self.route_examples: Dict[str, List[np.ndarray]] = {}
        self._initialized = False
        self._embedding_available: Optional[bool] = None

    def _load_cache(self) -> Dict[str, List[float]]:
        try:
            return json.loads(self.config.cache_file.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_cache(self) -> None:
        self.config.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.config.cache_file.write_text(json.dumps(self.embedding_cache), encoding="utf-8")

    def _cache_key(self, text: str) -> str:
        return hashlib.md5(text.encode()).hexdigest()

    def _remote_embedding(self, text: str) -> np.ndarray:
        data = json.dumps({"model": self.config.embed_model, "input": text}).encode()
        req = urllib.request.Request(f"{self.config.ollama_url}/api/embed", data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.config.timeout_seconds) as resp:
            payload = json.loads(resp.read().decode())
        return np.array(payload["embeddings"][0], dtype=float)

    def get_embedding_sync(self, text: str) -> np.ndarray:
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

    def expand_query(self, query: str) -> str:
        out = query.lower()
        extra = [v for k, v in HOMELAB_VOCAB.items() if k in out]
        return query + (" " + " ".join(extra) if extra else "")

    def normalize_french(self, query: str) -> str:
        q = query.lower().strip()
        for pattern, repl in [(r"^déploie\b", "deploy"), (r"^installe\b", "install"), (r"^configure\b", "configure"), (r"^redémarre\b", "restart"), (r"^sauvegarde\b", "backup"), (r"^restaure\b", "restore"), (r"^sécurise\b", "secure"), (r"^surveille\b", "monitoring")]:
            q = re.sub(pattern, repl, q)
        return q

    def keyword_check(self, query: str) -> Optional[Tuple[str, float]]:
        q = query.lower()
        scored = {}
        for route, keys in KEYWORD_OVERRIDES.items():
            score = sum(len(k.split()) * 0.3 for k in keys if k in q)
            if score > 0:
                scored[route] = min(score, 1.0)
        if not scored:
            return None
        route = max(scored, key=scored.get)
        return (route, scored[route]) if scored[route] >= self.config.keyword_threshold else None

    def detect_action_verb(self, query: str) -> Optional[str]:
        q = query.lower()
        if re.match(r"^(deploy|déploie|install|installe|configure|restart|redémarre|backup|sauvegarde|restore|restaure)\b", q):
            return "ops_request"
        if re.match(r"^(benchmark|test|expérimente|prototype)\b", q):
            return "experiment_request"
        return None

    def initialize(self) -> None:
        if self._initialized:
            return
        for route, concepts in ROUTE_CONCEPTS.items():
            embs = [self.get_embedding_sync(c) for c in concepts]
            self.route_examples[route] = embs
            self.route_centroids[route] = np.mean(embs, axis=0)
        self._initialized = True

    def _lexical_score(self, query: str, route: str) -> float:
        text = " ".join(ROUTE_CONCEPTS[route]).lower()
        q = set(re.findall(r"[a-zA-Zà-ÿ]+", query.lower()))
        t = set(re.findall(r"[a-zA-Zà-ÿ]+", text))
        return len(q & t) / max(len(q | t), 1)

    def route(self, query: str) -> RoutingResult:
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
            scores = {}
            for route, centroid in self.route_centroids.items():
                centroid_score = float(np.dot(qemb, centroid) / (np.linalg.norm(qemb) * np.linalg.norm(centroid)))
                max_score = max(float(np.dot(qemb, e) / (np.linalg.norm(qemb) * np.linalg.norm(e))) for e in self.route_examples[route])
                kw_score = kw[1] if kw and kw[0] == route else 0.0
                action_boost = 0.5 if action_route == route else 0.0
                scores[route] = centroid_score * self.config.blend_centroid + max_score * self.config.blend_embedding + kw_score * self.config.blend_keyword + action_boost
            method = "embedding"
        except EmbeddingUnavailable:
            scores = {route: self._lexical_score(normalized, route) + (kw[1] if kw and kw[0] == route else 0.0) + (0.5 if action_route == route else 0.0) for route in ROUTE_CONCEPTS}
            method = "keyword_only"
        best_route = max(scores, key=scores.get)
        if kw and kw[0] == best_route and kw[1] >= 0.5:
            method = "keyword_override" if method != "keyword_only" else method
        elif action_route == best_route:
            method = "action_verb" if method != "keyword_only" else method
        return RoutingResult(best_route, round(scores[best_route], 4), scores, method, round((time.time() - start) * 1000, 2))


def load_config(path: str | Path | None = None) -> RouterConfig:
    cfg = RouterConfig.from_env()
    if path:
        cfg = cfg.merge(json.loads(Path(path).read_text(encoding="utf-8")))
    return cfg
