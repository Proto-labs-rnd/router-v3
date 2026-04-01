from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from .config import RouterConfig
from .core import DomainAugmentedRouter


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="router-v3", description="Semantic message router")
    p.add_argument("--config", help="Path to JSON config file")
    p.add_argument("--log-level", default="INFO")
    sub = p.add_subparsers(dest="cmd", required=True)

    route = sub.add_parser("route", help="Route a query")
    route.add_argument("query")
    route.add_argument("--json", action="store_true")

    bench = sub.add_parser("benchmark", help="Run benchmark")
    bench.add_argument("--json", action="store_true")

    stats = sub.add_parser("status", help="Show configuration")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO))
    cfg = RouterConfig.from_file(args.config) if args.config else RouterConfig()
    router = DomainAugmentedRouter(cfg)
    if args.cmd == "route":
        result = router.route(args.query)
        payload = {"route": result.route, "confidence": result.confidence, "method": result.method, "latency_ms": result.latency_ms}
        print(json.dumps(payload) if args.json else f'{result.route} ({result.confidence:.3f}, {result.method})')
        return 0
    if args.cmd == "benchmark":
        from .testdata import BENCHMARK_CASES
        correct = sum(1 for q, exp in BENCHMARK_CASES if router.route(q).route == exp)
        payload = {"correct": correct, "total": len(BENCHMARK_CASES), "accuracy": round(correct/len(BENCHMARK_CASES)*100, 1)}
        print(json.dumps(payload) if args.json else f"{payload['accuracy']}%")
        return 0
    print(json.dumps(cfg.__dict__, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
