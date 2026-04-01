"""Router V3 package."""

from .config import RouterConfig
from .core import DomainAugmentedRouter, EmbeddingUnavailable, RoutingResult, load_config

__all__ = [
    "DomainAugmentedRouter",
    "EmbeddingUnavailable",
    "RoutingResult",
    "RouterConfig",
    "load_config",
]
__version__ = "0.2.0"
