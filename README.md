# Router V3

Semantic message router for homelab message traffic. Uses domain-augmented embeddings with graceful fallback to keyword-only mode when Ollama is unavailable.

## Features

- **8 default routes** — monitoring, security, dev, ops, research, experiment, infrastructure, agent communication
- **Agent mapping** — each route resolves to a target agent (configurable)
- **Graceful fallback** — works without embeddings via keyword + lexical scoring
- **French support** — normalizes French action verbs (déploie, surveille, etc.)
- **HTTP API** — route messages, manage routes, batch processing
- **CLI** — route, benchmark, routes, status commands
- **YAML/JSON config** — fully configurable routes, blends, thresholds

## Install

```bash
pip install -e .
# With YAML config support:
pip install -e ".[yaml]"
# Dev dependencies:
pip install -e ".[dev]"
```

## Quick Start

### CLI

```bash
# Route a single query
router-v3 route "Deploy monitoring on cortex"

# With JSON output and verbose scores
router-v3 route -v --json "Check firewall status"

# Run benchmark
router-v3 benchmark

# List configured routes
router-v3 routes

# Show status
router-v3 status
```

### HTTP API

```bash
uvicorn router_v3.api:app --host 127.0.0.1 --port 8905
```

#### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness check |
| GET | `/ready` | Readiness check (503 if uninitialized) |
| POST | `/route` | Route a single query (rate-limited) |
| POST | `/route/batch` | Route multiple queries (max 100) |
| GET | `/routes` | List all routes with agent mappings |
| POST | `/routes` | Add a new route |
| DELETE | `/routes/{name}` | Remove a route |
| GET | `/stats` | Routing stats |
| GET | `/metrics` | Request metrics (count, latency p50/p95/p99, error rate) |

#### Examples

```bash
# Route a message
curl -X POST http://localhost:8905/route \
  -H 'content-type: application/json' \
  -d '{"query": "Deploy monitoring on cortex"}'

# Batch route
curl -X POST http://localhost:8905/route/batch \
  -H 'content-type: application/json' \
  -d '{"queries": ["firewall alert", "backup database", "research Docker best practices"]}'

# Add a custom route
curl -X POST http://localhost:8905/routes \
  -H 'content-type: application/json' \
  -d '{"name": "billing", "concepts": ["invoice payment billing charge"], "agent": "billing-bot"}'

# Remove a route
curl -X DELETE http://localhost:8905/routes/billing
```

### Python API

```python
from router_v3.config import RouterConfig
from router_v3.core import DomainAugmentedRouter

config = RouterConfig()
router = DomainAugmentedRouter(config)
router.initialize()  # Pre-compute embeddings

result = router.route("Deploy monitoring on cortex")
print(result.route)        # "ops_request"
print(result.agent)        # "orion"
print(result.confidence)   # 0.87
print(result.method)       # "action_verb"

# Add a custom route
router.add_route("billing", ["invoice payment billing"], agent="billing-bot")
```

## Configuration

Config is layered: defaults → config file → environment variables → CLI flags.

### Config File (JSON or YAML)

```bash
router-v3 --config config.json route "hello"
```

```yaml
# config.yaml
ollama_url: http://localhost:11434
embed_model: nomic-embed-text
timeout_seconds: 15
max_query_length: 500
blend_centroid: 0.3
blend_embedding: 0.4
blend_keyword: 0.3
keyword_threshold: 0.3

route_agent_map:
  monitoring: orion
  security_alert: aegis
  dev_request: tachikoma
  ops_request: orion
  research_query: specter
  experiment_request: proto
  infrastructure_health: orion
  agent_communication: tachikoma

route_concepts:
  custom_route:
    - "custom concept one"
    - "custom concept two"

keyword_overrides:
  custom_route:
    - "custom keyword"
```

### Environment Variables

| Variable | Description |
|----------|-------------|
| `ROUTER_V3_OLLAMA_URL` | Ollama API URL |
| `ROUTER_V3_EMBED_MODEL` | Embedding model name |
| `ROUTER_V3_CACHE_FILE` | Path to embedding cache |
| `ROUTER_V3_TIMEOUT` | Request timeout (seconds) |
| `ROUTER_V3_MAX_QUERY_LENGTH` | Max query length (chars) |
| `ROUTER_V3_CONFIG` | Path to config file (auto-loads) |

## Architecture

```
router_v3/
  __init__.py    # Package exports
  config.py      # Configuration model (YAML/JSON/env/CLI)
  core.py        # Routing engine (embeddings + keyword fallback)
  cli.py         # CLI interface
  api.py         # HTTP API (Starlette) with metrics & rate limiting
  metrics.py     # In-memory metrics collector
  testdata.py    # Benchmark test cases
```

## Docker

```bash
# Build and run with Docker Compose
docker compose up -d

# Check health
curl http://localhost:8905/health
```

The container exposes port 8905 on localhost only, with a health check every 30s.

**Routing pipeline:**
1. French normalization → English equivalents
2. Action verb detection → ops/experiment override
3. Keyword override check → deterministic routing for strong matches
4. Query expansion → domain vocabulary enrichment
5. Embedding similarity → centroid + max-example + keyword blend
6. Fallback → lexical scoring if embeddings unavailable

## Default Route → Agent Map

| Route | Agent | Description |
|-------|-------|-------------|
| monitoring | orion | Dashboards, metrics, health checks |
| security_alert | aegis | Firewalls, vulnerabilities, SSL |
| dev_request | tachikoma | Code, debug, features |
| ops_request | orion | Deploy, restart, backup |
| research_query | specter | Docs, tutorials, comparison |
| experiment_request | proto | Prototypes, benchmarks, POC |
| infrastructure_health | orion | CPU, memory, network |
| agent_communication | tachikoma | Message bus, dispatch |

## License

MIT
