# Contributing to Router V3

## Development Setup

```bash
pip install -e ".[dev]"
```

## Running Tests

```bash
pytest tests/ -v
```

Tests don't require Ollama — they use dummy embeddings. The full benchmark accuracy test requires Ollama with `nomic-embed-text`.

## Project Structure

```
router_v3/
  config.py   — Configuration (RouterConfig dataclass)
  core.py     — Routing engine (DomainAugmentedRouter)
  cli.py      — CLI interface
  api.py      — HTTP API (Starlette)
  testdata.py — Benchmark test cases
tests/
  test_router.py — All tests
```

## Making Changes

1. Edit the relevant module
2. Add tests for new functionality
3. Run `pytest tests/ -v` — all must pass
4. Update CHANGELOG.md with your changes
5. Bump version in `pyproject.toml` and `__init__.py`

## Version Bumping

- **Patch** (0.2.x): bug fixes, minor improvements
- **Minor** (0.x.0): new features, API additions
- **Major** (x.0.0): breaking changes

## Adding Routes

Routes can be added via:
1. **Config file** — add to `route_concepts` and `keyword_overrides` in YAML/JSON
2. **API** — `POST /routes` with `{"name": "...", "concepts": [...], "agent": "..."}`
3. **Python** — `router.add_route("name", ["concept1", "concept2"], agent="bot")`

## Code Style

- Type hints on all public functions
- Docstrings on classes and public methods
- `from __future__ import annotations` in all files
- Max line length: 100 chars
