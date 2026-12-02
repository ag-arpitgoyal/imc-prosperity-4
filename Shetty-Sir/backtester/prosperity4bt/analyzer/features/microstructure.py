import numpy as np
import pandas as pd

from prosperity4bt.analyzer.config import AnalyzerConfig


def build_price_features(prices: pd.DataFrame, config: AnalyzerConfig) -> pd.DataFrame:
    if prices.empty:
        return prices.copy()

    df = prices.copy()
    df = df.sort_values(["product", "day", "timestamp"]).reset_index(drop=True)

    for col in ["bid_volume_2", "bid_volume_3", "ask_volume_2", "ask_volume_3"]:
        if col not in df.columns:
            df[col] = 0
    for col in ["bid_price_2", "bid_price_3", "ask_price_2", "ask_price_3"]:
        if col not in df.columns:
            df[col] = np.nan

    bid_total = df[["bid_volume_1", "bid_volume_2", "bid_volume_3"]].fillna(0).sum(axis=1)
    ask_total = df[["ask_volume_1", "ask_volume_2", "ask_volume_3"]].fillna(0).sum(axis=1)
    denom = (bid_total + ask_total).replace(0, np.nan)

    df["spread"] = df["ask_price_1"] - df["bid_price_1"]
    df["relative_spread"] = df["spread"] / df["mid_price"].replace(0, np.nan)
    df["mid_return"] = (
        df.groupby(["product", "day"], group_keys=False)["mid_price"].pct_change().fillna(0.0)
    )
    df["log_return"] = np.log(df["mid_price"] / df.groupby(["product", "day"])["mid_price"].shift(1)).fillna(0.0)
    df["cum_orderbook_return"] = df.groupby(["product", "day"], group_keys=False)["mid_return"].cumsum()
    df["bid_total_volume"] = bid_total
    df["ask_total_volume"] = ask_total
    df["book_imbalance"] = (bid_total - ask_total) / denom
    df["book_imbalance"] = df["book_imbalance"].replace([np.inf, -np.inf], np.nan).fillna(0.0)

    df["imbalance_curvature"] = (
        (df["bid_volume_1"] - 2 * df["bid_volume_2"] + df["bid_volume_3"]).fillna(0.0)
        - (df["ask_volume_1"] - 2 * df["ask_volume_2"] + df["ask_volume_3"]).fillna(0.0)
    )
    df["cum_imbalance"] = df.groupby(["product", "day"], group_keys=False)["book_imbalance"].cumsum()

    df["microprice"] = (
        df["bid_price_1"] * df["ask_volume_1"] + df["ask_price_1"] * df["bid_volume_1"]
    ) / (df["bid_volume_1"] + df["ask_volume_1"]).replace(0, np.nan)

    df["ma_fast"] = _rolling_by_group(df, "mid_price", config.ma_fast_window)
    df["ma_mid"] = _rolling_by_group(df, "mid_price", config.ma_mid_window)
    df["ma_slow"] = _rolling_by_group(df, "mid_price", config.ma_slow_window)
    df["trend_baseline"] = _rolling_by_group(df, "mid_price", config.trend_window)
    df["trend_corrected_price"] = df["mid_price"] - df["trend_baseline"]

    bb_std = _rolling_std_by_group(df, "mid_price", config.ma_mid_window)
    df["bb_upper"] = df["ma_mid"] + 2 * bb_std
    df["bb_lower"] = df["ma_mid"] - 2 * bb_std
    bb_range = (df["bb_upper"] - df["bb_lower"]).replace(0, np.nan)
    df["bb_pctb"] = (df["mid_price"] - df["bb_lower"]) / bb_range

    crossover_flag = (df["ma_fast"] > df["ma_mid"]).astype(int)
    prev_flag = crossover_flag.groupby([df["product"], df["day"]]).shift(1).fillna(crossover_flag)
    df["ma_cross_signal"] = crossover_flag - prev_flag

    rolling_mean = _rolling_by_group(df, "book_imbalance", config.imbalance_window)
    rolling_std = _rolling_std_by_group(df, "book_imbalance", config.imbalance_window, min_periods=10)
    rolling_std = rolling_std.replace(0, np.nan)
    df["imbalance_z"] = (df["book_imbalance"] - rolling_mean) / rolling_std
    df["imbalance_z"] = df["imbalance_z"].replace([np.inf, -np.inf], np.nan).fillna(0.0)
    df["imbalance_extreme_up"] = df["imbalance_z"] >= config.imbalance_extreme_sigma
    df["imbalance_extreme_down"] = df["imbalance_z"] <= -config.imbalance_extreme_sigma

    vol_short = _rolling_std_by_group(df, "mid_return", config.ma_fast_window, min_periods=5)
    vol_long = _rolling_std_by_group(df, "mid_return", config.ma_slow_window, min_periods=10)
    df["realized_vol_short"] = vol_short
    df["realized_vol_long"] = vol_long
    df["vol_ratio"] = (vol_short / vol_long.replace(0, np.nan)).fillna(1.0)
    df["vol_of_vol"] = _rolling_std_by_group(df, "realized_vol_short", config.ma_mid_window, min_periods=10)

    df["hurst_proxy"] = _hurst_proxy_by_group(df, config.ma_mid_window)

    cum_ret = df.groupby(["product", "day"], group_keys=False)["log_return"].cumsum()
    rolling_max = cum_ret.groupby([df["product"], df["day"]]).cummax()
    df["drawdown"] = cum_ret - rolling_max

    return df


def compute_microstructure_kpis(featured_prices: pd.DataFrame) -> pd.DataFrame:
    if featured_prices.empty:
        return pd.DataFrame()

    grouped = featured_prices.groupby(["product", "day"], as_index=False).agg(
        avg_spread=("spread", "mean"),
        p90_spread=("spread", lambda x: np.nanpercentile(x, 90)),
        avg_relative_spread=("relative_spread", "mean"),
        avg_bid_depth=("bid_total_volume", "mean"),
        avg_ask_depth=("ask_total_volume", "mean"),
        realized_vol=("mid_return", "std"),
        avg_abs_imbalance=("book_imbalance", lambda x: np.mean(np.abs(x))),
        ma_cross_count=("ma_cross_signal", lambda x: int((x != 0).sum())),
        max_drawdown=("drawdown", "min"),
        avg_hurst=("hurst_proxy", lambda x: x.dropna().mean() if x.dropna().shape[0] > 0 else np.nan),
    )
    grouped["liquidity_score"] = (
        1.0 / (1.0 + grouped["avg_spread"].clip(lower=0))
    ) * (grouped["avg_bid_depth"] + grouped["avg_ask_depth"]).clip(lower=1)
    return grouped


def _rolling_by_group(df: pd.DataFrame, col: str, window: int, min_periods: int = 1) -> pd.Series:
    return (
        df.groupby(["product", "day"], group_keys=False)[col]
        .rolling(window=window, min_periods=min_periods)
        .mean()
        .reset_index(level=[0, 1], drop=True)
    )


def _rolling_std_by_group(df: pd.DataFrame, col: str, window: int, min_periods: int = 1) -> pd.Series:
    return (
        df.groupby(["product", "day"], group_keys=False)[col]
        .rolling(window=window, min_periods=min_periods)
        .std()
        .reset_index(level=[0, 1], drop=True)
    )


def _hurst_proxy_by_group(df: pd.DataFrame, window: int) -> pd.Series:
    """Variance-ratio based Hurst exponent proxy. < 0.5 = mean reverting, > 0.5 = trending."""
    returns = df["log_return"]
    var_1 = (
        df.groupby(["product", "day"], group_keys=False)["log_return"]
        .rolling(window=window, min_periods=max(10, window // 2))
        .var()
        .reset_index(level=[0, 1], drop=True)
    )
    lag = max(2, window // 10)
    ret_agg = returns.rolling(window=lag).sum()
    var_n = (
        ret_agg.groupby([df["product"], df["day"]])
        .rolling(window=window, min_periods=max(10, window // 2))
        .var()
        .reset_index(level=[0, 1], drop=True)
    )
    ratio = (var_n / (lag * var_1).replace(0, np.nan)).replace([np.inf, -np.inf], np.nan)
    hurst = np.log(ratio.clip(lower=1e-8)) / (2 * np.log(lag)) + 0.5
    return hurst.clip(0, 1).fillna(0.5)
