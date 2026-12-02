from datamodel import TradingState
from strategies.strategy import SignalStrategy, PricingStrategy, JSON


class TrendSignalStrategy(SignalStrategy):
    """
    A Trend Following / Momentum Signal Strategy using dual Exponential Moving Averages (EMA).
    It returns a MACD signal (fast EMA - slow EMA).
    A positive signal indicates upward momentum (bullish).
    A negative signal indicates downward momentum (bearish).
    """

    def __init__(
        self, symbol: str, pricing_strategy: PricingStrategy, fast_alpha: float = 0.1, slow_alpha: float = 0.02
    ):
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.fast_alpha = fast_alpha
        self.slow_alpha = slow_alpha
        self.fast_ema: float | None = None
        self.slow_ema: float | None = None

    def get_signal(self, state: TradingState) -> float | None:
        price = self.pricing_strategy.get_price(state)
        if price is None:
            return None

        # Initialize EMAs on first tick
        if self.fast_ema is None or self.slow_ema is None:
            self.fast_ema = price
            self.slow_ema = price
            return 0.0

        # Update EMAs
        self.fast_ema = (self.fast_alpha * price) + (
            (1 - self.fast_alpha) * self.fast_ema
        )
        self.slow_ema = (self.slow_alpha * price) + (
            (1 - self.slow_alpha) * self.slow_ema
        )

        macd = self.fast_ema - self.slow_ema
        return macd

    def save(self) -> JSON:
        ps_state = self.pricing_strategy.save()
        return {"fast_ema": self.fast_ema, "slow_ema": self.slow_ema, "ps_state": ps_state}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            self.fast_ema = data.get("fast_ema")
            self.slow_ema = data.get("slow_ema")
            if "ps_state" in data:
                self.pricing_strategy.load(data["ps_state"])
