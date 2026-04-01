# Changelog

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
