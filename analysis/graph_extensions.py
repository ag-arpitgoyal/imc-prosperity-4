"""Extensible per-tick graph plugins (OBI-style): called in timestamp order with book row + TradingState."""

from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Protocol, Dict

import numpy as np
import pandas as pd

from datamodel import Symbol, TradingState, OrderDepth
from pricing_replay import fake_state, row_to_order_depth
from typing import Protocol, Dict, Callable, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from strategies.strategy import SignalStrategy

@dataclass
class SignalGraphPlugin:
    """Helper to wrap any SignalStrategy into a graph plugin for visualization."""
    strategy: SignalStrategy
    name: str = "signal"

    def reset(self) -> None:
        if hasattr(self.strategy, "reset"):
            self.strategy.reset()

    def step(self, row: pd.Series, state: TradingState, symbol: Symbol) -> float | None:
        return self.strategy.get_signal(state)


@dataclass
class PluginHighlight:
    """Config for highlighting regions on the main chart based on plugin output."""

    plugin_name: str
    condition: Callable[[float], Optional[str]]


# Global registry for highlights defined during snippet execution
_HIGHLIGHT_REGISTRY: list[PluginHighlight] = []


def add_highlight(
    plugin: GraphPlugin, condition: Callable[[float], Optional[str]]
) -> None:
    """
    Registers a highlight rule for a plugin.
    The 'condition' function takes the plugin's output value (float) and should
    return a CSS color string (e.g., 'rgba(255,0,0,0.2)') to highlight that tick,
    or None/empty string for no highlight.
    """
    if not hasattr(plugin, "name"):
        raise ValueError(
            "Plugin must have a 'name' attribute to be highlighted."
        )
    _HIGHLIGHT_REGISTRY.append(PluginHighlight(plugin.name, condition))


def clear_highlights() -> None:
    """Clears the global highlight registry."""
    _HIGHLIGHT_REGISTRY.clear()


class GraphPluginBase(ABC):
    """
    Optional base class for plugins (better IDE autocomplete than ``Protocol`` alone).

    The ``symbol`` argument is the same value as **pricing snippet** ``SYMBOL`` / ``PRODUCT``
    for that chart: the CSV ``product`` string (e.g. ``ASH_COATED_OSMIUM``) with **no**
    extra capitalization — it is **not** the identifier ``SYMBOL`` itself.
    """

    name: str

    def reset(self) -> None:
        pass

    @abstractmethod
    def step(
        self, row: pd.Series, state: TradingState, symbol: Symbol
    ) -> float | None: ...


class GraphPlugin(Protocol):
    """
    Stateful plugin: ``step`` runs once per CSV row (same order as pricing replay).

    ``state`` is a real ``TradingState`` with ``order_depths[symbol]`` set from the
    current row via ``row_to_order_depth`` / ``fake_state`` (bids in ``buy_orders``,
    asks in ``sell_orders`` with negative sizes, matching ``PricingStrategy.get_price``).
    """

    name: str

    def reset(self) -> None: ...

    def step(
        self, row: pd.Series, state: TradingState, symbol: Symbol
    ) -> float | None: ...


@dataclass
class OrderBookImbalancePlugin:
    """OBI ≈ (bid_vol − ask_vol) / (bid_vol + ask_vol) using top ``levels`` of the book."""

    levels: int = 3
    name: str = "obi"

    def __post_init__(self) -> None:
        self.levels = max(1, min(3, int(self.levels)))

    def reset(self) -> None:
        pass

    def step(
        self, row: pd.Series, state: TradingState, symbol: Symbol
    ) -> float | None:
        depth = state.order_depths.get(symbol)
        if depth is None:
            return 0.0
        bid_prices = sorted(depth.buy_orders.keys(), reverse=True)[: self.levels]
        ask_prices = sorted(depth.sell_orders.keys())[: self.levels]
        bid_v = float(sum(depth.buy_orders[p] for p in bid_prices))
        ask_v = float(
            sum(abs(depth.sell_orders[p]) for p in ask_prices)
        )
        s = bid_v + ask_v
        if s <= 0:
            return 0.0
        return float((bid_v - ask_v) / s)


def replay_graph_plugins(
    df_product: pd.DataFrame,
    symbol: Symbol,
    plugins: list[GraphPlugin],
) -> tuple[pd.DataFrame, list[PluginHighlight], str | None]:
    """
    Walk rows in timestamp order; each plugin contributes a column (float or NaN).
    Reuses plugin instances — reset() is called first.
    Returns (plugin_df, highlights, first_tick_error_traceback).
    """
    import traceback

    if not plugins:
        return pd.DataFrame({"timestamp": df_product["timestamp"]}), [], None

    for p in plugins:
        reset = getattr(p, "reset", None)
        if callable(reset):
            reset()

    df = df_product.sort_values("timestamp").copy()
    out: dict[str, list] = {"timestamp": []}

    # Ensure unique names for the DataFrame columns
    col_names = []
    seen: dict[str, int] = {}
    for p in plugins:
        base_name = getattr(p, "name", "plugin")
        name = base_name
        count = seen.get(base_name, 0)
        if count > 0:
            name = f"{base_name}_{count}"
        seen[base_name] = count + 1
        col_names.append(name)
        out[name] = []

    first_err = None

    for _, row in df.iterrows():
        ts = int(row["timestamp"])
        out["timestamp"].append(ts)
        depth = row_to_order_depth(row)
        state = fake_state(ts, symbol, depth)
        for i, p in enumerate(plugins):
            try:
                # Bound method: signature is (row, state) or (row, state, symbol) — no ``self``.
                n_params = len(inspect.signature(p.step).parameters)
                if n_params >= 3:
                    v = p.step(row, state, symbol)
                else:
                    v = p.step(row, state)
            except Exception:
                if first_err is None:
                    first_err = traceback.format_exc()
                v = np.nan
            out[col_names[i]].append(
                float(v) if v is not None and not pd.isna(v) else np.nan
            )

    return pd.DataFrame(out), list(_HIGHLIGHT_REGISTRY), first_err
