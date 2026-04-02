# Changelog

## 0.3.0 (2026-04-02)

### Added
- Request metrics: count, latency percentiles (p50/p95/p99), error rate, counters
- `GET /metrics` endpoint for metrics summary
- `GET /ready` readiness probe (returns 503 if uninitialized)
- Rate limiting middleware (100 req/min per IP, configurable)
- Input sanitization: query length capped at 2000 chars, type validation on batch/route add
- Docker Compose with health check and `labs-net` network
- Dockerfile for containerized deployment
- GitHub Actions CI (Python 3.11/3.12, ruff lint, pytest, benchmark)
- Startup/shutdown lifecycle via Starlette lifespan context manager
- 32 new tests: metrics, rate limiting, readiness, input sanitization, middleware integration, edge cases

### Changed
- API: `GET /route` now returns 429 when rate-limited
- API: `POST /route` sanitizes query to max 2000 chars
- API: `POST /routes` validates concept strings are non-empty
- Batch endpoint validates each query is a string

## 0.2.0 (2026-04-01)

### Added
- Route management API: POST /routes, DELETE /routes/{name}, GET /routes
- Batch routing endpoint: POST /route/batch (max 100 queries)
- YAML config support (via pyyaml optional dep)
- Agent mapping in RoutingResult — `result.agent` returns mapped agent
- Route management at runtime: `router.add_route()`, `router.remove_route()`
- Config validation with `cfg.validate()` returning warnings
- 40 test cases in benchmark (up from 8)
- 40+ unit tests covering config, routing, CLI, API, fallback, route management
- Edge case regression tests
- CONTRIBUTING.md

### Changed
- Removed duplicate monolithic `router.py` (718 LOC dead code)
- Config now supports `route_concepts`, `keyword_overrides`, `route_agent_map` as first-class fields
- Config merge extends dicts instead of replacing
- CLI: added `routes` and `status` subcommands, verbose mode, log level flag
- API: structured error responses, proper HTTP status codes
- Default log level: WARNING (was INFO)

### Fixed
- API returns proper 400/404/503 status codes instead of 500
- Batch endpoint validates input and limits size
- Cache save errors are logged, not raised

## 0.1.0 (2026-03-29)

- Initial forge from Router V3 handoff
- CLI, config support, HTTP API, tests, fallback routing
