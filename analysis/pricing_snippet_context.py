"""
Symbols injected for **pricing snippets** in ``analysis/dashboard.py`` (``exec``).

Point your IDE / Pylance at the ``analysis`` folder (or repo root) and use::

    from pricing_snippet_context import (
        SYMBOL,
        MidPriceStrategy,
        MicropriceStrategy,
        ...
    )

in a scratch file while editing snippets. At runtime the dashboard sets
``SYMBOL`` / ``PRODUCT`` per product; this module only documents types for
static analysis. Graph plugins use the same product id; see
``graph_plugin_context.py``. **All-in-one IDE imports:** ``dashboard_ide_context``.
"""

from __future__ import annotations

from strategies.market_making import *
from strategies.strategy import PricingStrategy, limits as strategy_limits

# Placeholder; the dashboard overwrites per product when executing snippets.
SYMBOL: str = "PRODUCT"
PRODUCT: str = "PRODUCT"

__all__ = [
    "EMAPricingStrategy",
    "Level2PricingStrategy",
    "LinearDriftStrategy",
    "MicropriceStrategy",
    "MidPriceStrategy",
    "MidPriceWorstStrategy",
    "PRODUCT",
    "PricingStrategy",
    "SMAPricingStrategy",
    "SYMBOL",
    "VolumeWeightedPricingStrategy",
    "strategy_limits",
]
