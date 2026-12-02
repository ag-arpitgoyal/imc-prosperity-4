import pandas as pd

from prosperity4bt.analyzer.config import DEFAULT_CONFIG
from prosperity4bt.analyzer.features.microstructure import build_price_features, compute_microstructure_kpis


def test_build_price_features_adds_core_columns():
    prices = pd.DataFrame(
        [
            {
                "day": -1,
                "timestamp": 0,
                "product": "TOMATOES",
                "bid_price_1": 99,
                "bid_volume_1": 10,
                "ask_price_1": 101,
                "ask_volume_1": 10,
                "mid_price": 100.0,
            },
            {
                "day": -1,
                "timestamp": 100,
                "product": "TOMATOES",
                "bid_price_1": 100,
                "bid_volume_1": 12,
                "ask_price_1": 102,
                "ask_volume_1": 9,
                "mid_price": 101.0,
            },
        ]
    )
    featured = build_price_features(prices, DEFAULT_CONFIG)
    assert {"spread", "book_imbalance", "ma_fast", "trend_corrected_price", "imbalance_z"}.issubset(featured.columns)
    assert len(featured) == 2


def test_compute_microstructure_kpis_generates_one_row_per_product_day():
    prices = pd.DataFrame(
        [
            {
                "day": -1,
                "timestamp": ts,
                "product": "EMERALDS",
                "bid_price_1": 99 + i,
                "bid_volume_1": 10 + i,
                "ask_price_1": 101 + i,
                "ask_volume_1": 8 + i,
                "mid_price": 100.0 + i,
            }
            for i, ts in enumerate([0, 100, 200, 300])
        ]
    )
    featured = build_price_features(prices, DEFAULT_CONFIG)
    kpis = compute_microstructure_kpis(featured)
    assert len(kpis) == 1
    assert kpis.iloc[0]["product"] == "EMERALDS"
    assert kpis.iloc[0]["day"] == -1
