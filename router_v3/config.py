from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import os
from typing import Any


@dataclass(slots=True)
class RouterConfig:
    ollama_url: str = "http://localhost:11434"
    embed_model: str = "nomic-embed-text"
    cache_file: Path = Path.home() / ".cache" / "router-v3" / "embeddings.json"
    timeout_seconds: float = 15.0
    blend_embedding: float = 0.4
    blend_centroid: float = 0.3
    blend_keyword: float = 0.3
    keyword_threshold: float = 0.3
    max_query_length: int = 500
    route_agent_map: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_file(cls, path: str | Path | None) -> "RouterConfig":
        cfg = cls()
        if not path:
            return cfg
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cfg.merge(data)

    def merge(self, data: dict[str, Any]) -> "RouterConfig":
        out = RouterConfig(**{**self.__dict__})
        for key, value in data.items():
            if hasattr(out, key):
                setattr(out, key, value)
        if isinstance(out.cache_file, str):
            out.cache_file = Path(out.cache_file)
        return out

    @classmethod
    def from_env(cls) -> "RouterConfig":
        cfg = cls()
        if os.getenv("ROUTER_V3_OLLAMA_URL"):
            cfg.ollama_url = os.environ["ROUTER_V3_OLLAMA_URL"]
        if os.getenv("ROUTER_V3_EMBED_MODEL"):
            cfg.embed_model = os.environ["ROUTER_V3_EMBED_MODEL"]
        if os.getenv("ROUTER_V3_CACHE_FILE"):
            cfg.cache_file = Path(os.environ["ROUTER_V3_CACHE_FILE"])
        return cfg
