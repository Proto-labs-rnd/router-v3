"""Example: Basic usage of Router V3."""

from router_v3.config import RouterConfig
from router_v3.core import DomainAugmentedRouter

# Create a router with default config
config = RouterConfig()
router = DomainAugmentedRouter(config)

# Initialize (pre-compute embeddings for routes)
# Requires Ollama running with nomic-embed-text
try:
    router.initialize()
except Exception:
    print("Ollama unavailable, using keyword-only fallback")

# Route a message
result = router.route("Deploy monitoring on cortex")
print(f"Route: {result.route}")
print(f"Agent: {result.agent}")
print(f"Confidence: {result.confidence:.3f}")
print(f"Method: {result.method}")
print(f"Latency: {result.latency_ms:.1f}ms")

# Route another
result2 = router.route("Security alert: firewall breach")
print(f"\nRoute: {result2.route}")
print(f"Agent: {result2.agent}")

# Add a custom route
router.add_route("billing", ["invoice payment billing subscription charge"], agent="billing-bot")
print(f"\nRoutes: {router.list_routes()}")

# Resolve agent for a route
print(f"Agent for 'monitoring': {config.resolve_agent('monitoring')}")
