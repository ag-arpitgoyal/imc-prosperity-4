import math
from collections import deque
from datamodel import TradingState
from strategies.strategy import Strategy, JSON


class MeanReversionStrategy(Strategy):
    """
    A Mean Reversion Strategy that uses a moving average to estimate fair value.
    It buys when the price significantly drops below the moving average and sells
    when it rises significantly above it.
    """

    def __init__(
        self,
        symbol: str,
        window_size: int = 20,
        threshold_std_dev: float = 2.0,
    ):
        super().__init__(symbol)
        self.window_size = window_size
        self.threshold_std_dev = threshold_std_dev
        self.history = deque(maxlen=window_size)

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid_price = (best_bid + best_ask) / 2.0

        self.history.append(mid_price)

        if len(self.history) < 2:
            return  # Not enough data for std dev calculation

        # Calculate moving average and standard deviation
        sma = sum(self.history) / len(self.history)
        variance = sum((p - sma) ** 2 for p in self.history) / len(
            self.history
        )
        std_dev = math.sqrt(variance)

        # Use a minimum std dev to avoid division by zero or tiny thresholds on static prices
        std_dev = max(std_dev, 1.0)

        threshold = self.threshold_std_dev * std_dev

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # If current price is significantly below the SMA, we buy (expecting mean reversion upwards)
        if mid_price < sma - threshold and to_buy > 0:
            for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                if ask_price <= sma:  # Buy up to the mean
                    qty = min(to_buy, -ask_vol)
                    if qty > 0:
                        self.buy(ask_price, qty, "Mean Reversion Buy")
                        to_buy -= qty

        # If current price is significantly above the SMA, we sell (expecting mean reversion downwards)
        elif mid_price > sma + threshold and to_sell > 0:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                if bid_price >= sma:  # Sell down to the mean
                    qty = min(to_sell, bid_vol)
                    if qty > 0:
                        self.sell(bid_price, qty, "Mean Reversion Sell")
                        to_sell -= qty

    def save(self) -> JSON:
        return list(self.history)

    def load(self, data: JSON) -> None:
        if isinstance(data, list):
            self.history = deque(data, maxlen=self.window_size)
