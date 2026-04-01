"""CLI for Router V3.

Commands:
    route       Route a single query
    benchmark   Run accuracy benchmark
    routes      List configured routes
    status      Show configuration and health
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .config import RouterConfig
from .core import DomainAugmentedRouter


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="router-v3",
        description="Semantic message router with domain-augmented embeddings and graceful fallback",
    )
    p.add_argument("--config", help="Path to JSON or YAML config file")
    p.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Log level (default: WARNING)",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    route_p = sub.add_parser("route", help="Route a query to the best matching route")
    route_p.add_argument("query", help="The query text to route")
    route_p.add_argument("--json", action="store_true", help="Output as JSON")
    route_p.add_argument(
        "-v", "--verbose", action="store_true", help="Show all route scores"
    )

    bench = sub.add_parser("benchmark", help="Run accuracy benchmark against test cases")
    bench.add_argument("--json", action="store_true", help="Output as JSON")

    routes_p = sub.add_parser("routes", help="List configured routes")
    routes_p.add_argument("--json", action="store_true", help="Output as JSON")

    status_p = sub.add_parser("status", help="Show configuration and health status")
    status_p.add_argument("--json", action="store_true", help="Output as JSON")

    return p


def _load_config(args: argparse.Namespace) -> RouterConfig:
    """Load config respecting --config flag and env vars."""
    if args.config:
        return RouterConfig.from_file(args.config)
    return RouterConfig.from_env()


def _make_router(cfg: RouterConfig) -> DomainAugmentedRouter:
    """Create a router, catching embedding unavailability gracefully."""
    router = DomainAugmentedRouter(cfg)
    try:
        router.initialize()
    except Exception as exc:
        logging.warning("Embedding init failed, keyword-only mode: %s", exc)
    return router


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg = _load_config(args)

    if args.cmd == "route":
        router = _make_router(cfg)
        result = router.route(args.query)
        payload = {
            "route": result.route,
            "confidence": result.confidence,
            "method": result.method,
            "latency_ms": result.latency_ms,
            "agent": result.agent,
        }
        if args.verbose:
            payload["scores"] = result.scores
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            agent_str = f" → {result.agent}" if result.agent else ""
            print(f"{result.route}{agent_str} ({result.confidence:.3f}, {result.method}, {result.latency_ms:.1f}ms)")
        return 0

    if args.cmd == "benchmark":
        from .testdata import BENCHMARK_CASES

        router = _make_router(cfg)
        results = []
        correct = 0
        for query, expected in BENCHMARK_CASES:
            r = router.route(query)
            ok = r.route == expected
            correct += ok
            results.append(
                {
                    "query": query,
                    "expected": expected,
                    "got": r.route,
                    "correct": ok,
                    "confidence": r.confidence,
                    "method": r.method,
                }
            )
        payload = {
            "correct": correct,
            "total": len(BENCHMARK_CASES),
            "accuracy": round(correct / len(BENCHMARK_CASES) * 100, 1),
            "results": results,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"Accuracy: {payload['accuracy']}% ({correct}/{len(BENCHMARK_CASES)})")
            failures = [r for r in results if not r["correct"]]
            if failures:
                print("\nFailures:")
                for f in failures:
                    print(f"  ❌ '{f['query']}' → {f['got']} (expected {f['expected']})")
        return 0 if correct == len(BENCHMARK_CASES) else 1

    if args.cmd == "routes":
        routes = list(cfg.route_concepts.keys())
        if args.json:
            print(json.dumps({
                "routes": routes,
                "agent_map": cfg.route_agent_map,
            }, indent=2))
        else:
            for r in routes:
                agent = cfg.route_agent_map.get(r, "")
                print(f"  {r}" + (f" → {agent}" if agent else ""))
        return 0

    if args.cmd == "status":
        warnings = cfg.validate()
        payload = {
            "ollama_url": cfg.ollama_url,
            "embed_model": cfg.embed_model,
            "cache_file": str(cfg.cache_file),
            "routes": len(cfg.route_concepts),
            "warnings": warnings,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"Ollama:   {cfg.ollama_url}")
            print(f"Model:    {cfg.embed_model}")
            print(f"Cache:    {cfg.cache_file}")
            print(f"Routes:   {len(cfg.route_concepts)}")
            if warnings:
                print(f"Warnings: {', '.join(warnings)}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
