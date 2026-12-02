"""
Static-analysis helpers for **graph plugin** snippets executed in ``dashboard.py``.

Use the same workflow as ``pricing_snippet_context.py``: open a scratch ``.py`` file,
import from here, and point Pylance at the repo root (or ``analysis/``) so types resolve.
For **one combined import** (pricing + graph + ``np`` / ``pd``), use
``dashboard_ide_context`` instead.

**Product id (``symbol`` argument)**  
At runtime, ``step(..., symbol)`` is the exact same string as:

- the CSV ``product`` column for that chart, and
- ``SYMBOL`` / ``PRODUCT`` injected into the **pricing** snippet for that product.

There is **no** extra ``.upper()`` / ``.lower()`` — if the CSV says ``ASH_COATED_OSMIUM``,
that is what you get. The **Python parameter** is lowercase ``symbol`` (PEP 8); the
**pricing** snippet uses the convention ``SYMBOL`` / ``PRODUCT`` (uppercase names) for the
same *value*. In graph plugins the dashboard also injects ``SYMBOL`` and ``PRODUCT`` into
``exec`` so snippet code can reference them like pricing snippets.
"""

from __future__ import annotations

from typing import TypedDict

from datamodel import OrderDepth, Symbol, TradingState

from graph_extensions import (
    GraphPlugin,
    GraphPluginBase,
    OrderBookImbalancePlugin,
    add_highlight,
    replay_graph_plugins,
)
from pricing_replay import fake_state, row_to_order_depth

# Placeholders for IDE only; the dashboard sets these per product when running plugins.
SYMBOL: Symbol = "PRODUCT"
PRODUCT: Symbol = "PRODUCT"


class MarketPriceBookRow(TypedDict, total=False):
    """Keys commonly present on ``prices_*.csv`` / backtest log rows (not all every tick)."""

    day: int
    timestamp: int
    product: str
    mid_price: float
    profit_and_loss: float
    bid_price_1: int
    bid_volume_1: int
    bid_price_2: int
    bid_volume_2: int
    bid_price_3: int
    bid_volume_3: int
    ask_price_1: int
    ask_volume_1: int
    ask_price_2: int
    ask_volume_2: int
    ask_price_3: int
    ask_volume_3: int


__all__ = [
    "GraphPlugin",
    "GraphPluginBase",
    "MarketPriceBookRow",
    "OrderBookImbalancePlugin",
    "OrderDepth",
    "PRODUCT",
    "SYMBOL",
    "TradingState",
    "add_highlight",
    "fake_state",
    "replay_graph_plugins",
    "row_to_order_depth",
]
