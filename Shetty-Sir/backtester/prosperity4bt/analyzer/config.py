from dataclasses import dataclass


@dataclass(frozen=True)
class AnalyzerConfig:
    ma_fast_window: int = 20
    ma_mid_window: int = 40
    ma_slow_window: int = 100
    trend_window: int = 120
    imbalance_window: int = 80
    imbalance_extreme_sigma: float = 2.0
    adverse_horizon_steps: int = 5


DEFAULT_CONFIG = AnalyzerConfig()
