import numpy as np
import pandas as pd


def compute_strategy_metrics(activities: pd.DataFrame, trades: pd.DataFrame) -> dict:
    """Compute comprehensive strategy performance metrics from backtest output."""
    metrics = {}

    if activities.empty:
        return metrics

    last_ts = activities.groupby("product", as_index=False).last()
    total_pnl = last_ts["profit_and_loss"].sum() if "profit_and_loss" in last_ts.columns else 0.0
    metrics["total_pnl"] = total_pnl

    pnl_ts = _build_pnl_timeseries(activities)
    if pnl_ts is not None and len(pnl_ts) > 1:
        returns = pnl_ts["total_pnl"].diff().fillna(0.0)
        n = len(returns)
        mean_ret = returns.mean()
        std_ret = returns.std()

        metrics["sharpe_ratio"] = (mean_ret / std_ret) * np.sqrt(n) if std_ret > 0 else 0.0
        downside = returns[returns < 0].std()
        metrics["sortino_ratio"] = (mean_ret / downside) * np.sqrt(n) if downside > 0 else 0.0

        cum_pnl = pnl_ts["total_pnl"].values
        running_max = np.maximum.accumulate(cum_pnl)
        drawdowns = cum_pnl - running_max
        metrics["max_drawdown"] = float(np.min(drawdowns))

        trough_idx = int(np.argmin(drawdowns))
        peak_before_trough = int(np.argmax(cum_pnl[:trough_idx + 1])) if trough_idx > 0 else 0
        metrics["max_dd_duration"] = trough_idx - peak_before_trough

        recovery_idx = trough_idx
        peak_val = running_max[trough_idx]
        for j in range(trough_idx + 1, len(cum_pnl)):
            if cum_pnl[j] >= peak_val:
                recovery_idx = j
                break
        else:
            recovery_idx = len(cum_pnl) - 1
        metrics["max_dd_recovery"] = recovery_idx - trough_idx

        metrics["total_return"] = float(cum_pnl[-1] - cum_pnl[0]) if len(cum_pnl) > 0 else 0.0
        metrics["volatility"] = float(std_ret)
        metrics["skewness"] = float(returns.skew())
        metrics["kurtosis"] = float(returns.kurtosis())

        var_95 = np.percentile(returns, 5)
        metrics["var_95"] = float(var_95)
        cvar_95 = returns[returns <= var_95].mean()
        metrics["cvar_95"] = float(cvar_95) if not np.isnan(cvar_95) else 0.0

        positive_steps = (returns > 0).sum()
        metrics["win_rate"] = float(positive_steps / n) if n > 0 else 0.0
        gross_profit = returns[returns > 0].sum()
        gross_loss = abs(returns[returns < 0].sum())
        metrics["profit_factor"] = float(gross_profit / gross_loss) if gross_loss > 0 else float("inf")

        metrics["calmar_ratio"] = float(total_pnl / abs(metrics["max_drawdown"])) if metrics["max_drawdown"] != 0 else 0.0

    if not trades.empty and "symbol" in trades.columns:
        metrics["total_trades"] = len(trades)
        metrics["avg_trade_size"] = float(trades["quantity"].mean()) if "quantity" in trades.columns else 0.0
        metrics["total_volume"] = float(trades["quantity"].sum()) if "quantity" in trades.columns else 0.0

    per_product = _per_product_pnl(activities)
    metrics["per_product"] = per_product

    return metrics


def _build_pnl_timeseries(activities: pd.DataFrame) -> pd.DataFrame:
    if "profit_and_loss" not in activities.columns or "timestamp" not in activities.columns:
        return None

    per_product = activities.groupby(["timestamp", "product"], as_index=False)["profit_and_loss"].last()
    pivot = per_product.groupby("timestamp", as_index=False)["profit_and_loss"].sum()
    pivot = pivot.rename(columns={"profit_and_loss": "total_pnl"}).sort_values("timestamp")
    return pivot.reset_index(drop=True)


def build_per_product_pnl_timeseries(activities: pd.DataFrame) -> pd.DataFrame:
    if "profit_and_loss" not in activities.columns:
        return pd.DataFrame()
    return activities.groupby(["timestamp", "product"], as_index=False)["profit_and_loss"].last().sort_values("timestamp")


def build_position_series(trades: pd.DataFrame) -> pd.DataFrame:
    """Estimate cumulative position from trade history, one row per timestamp per symbol."""
    if trades.empty or "symbol" not in trades.columns:
        return pd.DataFrame()

    results = []
    for symbol in trades["symbol"].unique():
        sym = trades[trades["symbol"] == symbol].sort_values("timestamp").copy()
        signed_qty = sym.apply(
            lambda r: r["quantity"] if str(r.get("buyer", "")) == "SUBMISSION"
            else (-r["quantity"] if str(r.get("seller", "")) == "SUBMISSION" else 0),
            axis=1,
        )
        sym["position"] = signed_qty.cumsum()
        last_per_ts = sym.groupby("timestamp", as_index=False)["position"].last()
        last_per_ts["symbol"] = symbol
        results.append(last_per_ts)
    if not results:
        return pd.DataFrame()
    return pd.concat(results, ignore_index=True).sort_values(["symbol", "timestamp"]).reset_index(drop=True)


def _per_product_pnl(activities: pd.DataFrame) -> dict:
    if "profit_and_loss" not in activities.columns:
        return {}
    last = activities.groupby("product").last()
    return {product: float(row["profit_and_loss"]) for product, row in last.iterrows()}
