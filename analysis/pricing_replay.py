"""Replay PricingStrategy.get_price on historical CSV order book rows."""

from __future__ import annotations

from typing import Mapping

import numpy as np
import pandas as pd

from datamodel import OrderDepth, TradingState
from strategies.strategy import PricingStrategy


def row_to_order_depth(row: pd.Series) -> OrderDepth:
    """Build OrderDepth from a prices CSV row (L1–L3). Ask sizes are negative."""
    od = OrderDepth()
    for i in range(1, 4):
        bp, bv = row.get(f"bid_price_{i}"), row.get(f"bid_volume_{i}")
        if pd.notna(bp) and pd.notna(bv):
            p, v = int(bp), int(bv)
            if v != 0:
                od.buy_orders[p] = v
        ap, av = row.get(f"ask_price_{i}"), row.get(f"ask_volume_{i}")
        if pd.notna(ap) and pd.notna(av):
            p, v = int(ap), int(av)
            if v != 0:
                od.sell_orders[p] = -v
    return od


def fake_state(timestamp: int, symbol: str, depth: OrderDepth) -> TradingState:
    """Minimal TradingState: only order_depths populated for ``symbol``."""
    return TradingState(
        timestamp=int(timestamp),
        listings={},
        order_depths={symbol: depth},
        own_trades={},
        market_trades={},
        position={symbol: 0},
        observations={},
        traderData="",
    )


def replay_fair_values(
    df_product: pd.DataFrame,
    symbol: str,
    strategies: Mapping[str, PricingStrategy],
) -> pd.DataFrame:
    """
    Walk rows in timestamp order and record ``mid_price`` plus each strategy's
    ``get_price`` (None -> NaN). Reuses the same strategy instances so SMA/EMA/L2
    state carries forward.
    """
    if not strategies:
        raise ValueError("strategies must be non-empty")

    df = df_product.sort_values("timestamp").copy()
    out: dict[str, list] = {"timestamp": [], "mid_price": []}
    for name in strategies:
        out[name] = []

    for _, row in df.iterrows():
        ts = int(row["timestamp"])
        out["timestamp"].append(ts)
        mid = row.get("mid_price")
        out["mid_price"].append(float(mid) if pd.notna(mid) else np.nan)

        depth = row_to_order_depth(row)
        state = fake_state(ts, symbol, depth)

        for name, strat in strategies.items():
            price = strat.get_price(state)
            out[name].append(float(price) if price is not None else np.nan)

    return pd.DataFrame(out)
