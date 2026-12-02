import numpy as np
import pandas as pd

from prosperity4bt.analyzer.config import AnalyzerConfig


def compute_execution_diagnostics(
    featured_prices: pd.DataFrame,
    trades: pd.DataFrame,
    config: AnalyzerConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if trades.empty or featured_prices.empty:
        return pd.DataFrame(), pd.DataFrame()

    price_view = featured_prices[["day", "timestamp", "product", "mid_price"]].rename(columns={"product": "symbol"})
    merged = trades.merge(price_view, on=["day", "timestamp", "symbol"], how="left")
    merged = merged.dropna(subset=["mid_price", "price", "quantity"]).copy()
    if merged.empty:
        return pd.DataFrame(), pd.DataFrame()

    merged = merged.sort_values(["symbol", "day", "timestamp"]).reset_index(drop=True)
    merged["effective_spread"] = 2.0 * np.abs(merged["price"] - merged["mid_price"])
    merged["notional"] = merged["price"] * merged["quantity"]

    merged["future_mid"] = (
        merged.groupby(["symbol", "day"], group_keys=False)["mid_price"].shift(-config.adverse_horizon_steps)
    )
    merged["adverse_move"] = merged["future_mid"] - merged["mid_price"]
    merged["adverse_move_abs"] = np.abs(merged["adverse_move"])

    summary = merged.groupby(["symbol", "day"], as_index=False).agg(
        trades_count=("symbol", "count"),
        avg_effective_spread=("effective_spread", "mean"),
        median_effective_spread=("effective_spread", "median"),
        avg_adverse_move_abs=("adverse_move_abs", "mean"),
        total_notional=("notional", "sum"),
    )
    return merged, summary
