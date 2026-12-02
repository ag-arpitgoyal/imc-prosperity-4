import numpy as np
import pandas as pd


def build_opportunity_scores(kpis: pd.DataFrame, execution_summary: pd.DataFrame) -> pd.DataFrame:
    if kpis.empty:
        return pd.DataFrame()

    df = kpis.copy()
    if not execution_summary.empty:
        ex = execution_summary.rename(columns={"symbol": "product"})
        df = df.merge(ex[["product", "day", "avg_effective_spread", "avg_adverse_move_abs"]], on=["product", "day"], how="left")
    else:
        df["avg_effective_spread"] = np.nan
        df["avg_adverse_move_abs"] = np.nan

    df["trend_signal"] = df["ma_cross_count"] / (1 + df["avg_abs_imbalance"])
    df["vol_signal"] = df["realized_vol"].fillna(0.0)
    df["liquidity_signal"] = np.log1p(df["liquidity_score"].clip(lower=0))
    df["execution_penalty"] = (
        df["avg_effective_spread"].fillna(df["avg_spread"]) + df["avg_adverse_move_abs"].fillna(0.0)
    )

    df["opportunity_score"] = (
        1.2 * _zscore(df["trend_signal"])
        + 1.0 * _zscore(df["vol_signal"])
        + 0.8 * _zscore(df["liquidity_signal"])
        - 1.0 * _zscore(df["execution_penalty"])
    )
    df["opportunity_rank"] = df["opportunity_score"].rank(ascending=False, method="dense").astype(int)
    return df.sort_values(["opportunity_rank", "product", "day"]).reset_index(drop=True)


def _zscore(series: pd.Series) -> pd.Series:
    std = series.std(ddof=0)
    if std == 0 or np.isnan(std):
        return pd.Series(0.0, index=series.index)
    return (series - series.mean()) / std
