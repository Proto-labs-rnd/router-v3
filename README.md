# Router V3

Semantic message router for Labs message traffic.

## Install

```bash
pip install -e .
```

## Usage

```bash
router-v3 route "Deploy monitoring on cortex"
router-v3 benchmark
router-v3 status
```

## Config

Optional JSON config via `--config`:

```json
{
  "ollama_url": "http://127.0.0.1:11434",
  "embed_model": "nomic-embed-text",
  "max_query_length": 500
}
```

Environment overrides:
- `ROUTER_V3_OLLAMA_URL`
- `ROUTER_V3_EMBED_MODEL`
- `ROUTER_V3_CACHE_FILE`

## API

```bash
uvicorn router_v3.api:app --host 127.0.0.1 --port 8905
```

Endpoints:
- `GET /health`
- `POST /route`
- `GET /stats`

## Architecture

- `router_v3/core.py` — routing logic, embeddings, fallback
- `router_v3/config.py` — config model
- `router_v3/cli.py` — CLI
- `router_v3/api.py` — HTTP API

## Examples

See `examples/basic_usage.py`.
