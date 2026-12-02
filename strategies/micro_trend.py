import math
from collections import deque
from datamodel import TradingState
from strategies.strategy import Strategy, JSON
from strategies.market_making import PricingStrategy


class MicroTrendStrategy(Strategy):
    """
    A Market Making strategy that detects short-term micro-trends (momentum)
    on mean-reverting or oscillating assets.

    It calculates the slope of the Fair Value (or Mid Price) over a short window.
    If the slope is strongly positive (uptrend), it stops selling and buys aggressively.
    If the slope is strongly negative (downtrend), it stops buying and sells aggressively.
    Otherwise, it acts as a standard passive market maker.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        trend_window: int = 10,
        trend_threshold: float = 1.5,
        spread_half: float = 1.0,
        sweep_offset: float = 5.0,
    ):
        """
        :param trend_window: Number of ticks to look back to calculate the slope.
        :param trend_threshold: The minimum price change over the window to be considered a trend.
        :param sweep_offset: How deep into the orderbook to sweep when a trend triggers.
        """
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.trend_window = trend_window
        self.trend_threshold = trend_threshold
        self.spread_half = spread_half
        self.sweep_offset = sweep_offset
        self.history = deque(maxlen=trend_window)

    def act(self, state: TradingState) -> None:
        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        best_bid = (
            max(order_depth.buy_orders.keys())
            if order_depth.buy_orders
            else None
        )
        best_ask = (
            min(order_depth.sell_orders.keys())
            if order_depth.sell_orders
            else None
        )

        # 1. Get Fair Value and Update History
        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            if best_bid is not None and best_ask is not None:
                fair_value = (best_bid + best_ask) / 2.0
            else:
                return

        self.history.append(fair_value)

        if len(self.history) < self.trend_window:
            # Not enough data for trend detection yet. Behave passively.
            if to_buy > 0 and best_bid is not None:
                self.buy(best_bid, to_buy, "Initial Mm Buy")
            if to_sell > 0 and best_ask is not None:
                self.sell(best_ask, to_sell, "Initial Mm Sell")
            return

        # 2. Detect Micro-Trend (Rate of Change / Slope)
        # Compare the current FV to the FV `trend_window` ticks ago
        past_fv = self.history[0]
        price_change = fair_value - past_fv

        is_uptrend = price_change > self.trend_threshold
        is_downtrend = price_change < -self.trend_threshold

        self._trend_active = is_uptrend or is_downtrend

        # 3. React to the Trend
        target_buy_price = math.floor(fair_value - self.spread_half)
        target_sell_price = math.ceil(fair_value + self.spread_half)

        if is_uptrend:
            # Micro-Uptrend: The price is surging quickly.
            # ACTION: Stop selling (cancel asks). Buy aggressively to ride the wave.
            if to_buy > 0:
                # Sweep the asks if they are reasonable
                if best_ask is not None and best_ask <= fair_value + self.sweep_offset:
                    for ask_price, ask_vol in sorted(
                        order_depth.sell_orders.items()
                    ):
                        if ask_price <= fair_value + self.sweep_offset and to_buy > 0:
                            qty = min(to_buy, -ask_vol)
                            if qty > 0:
                                self.buy(
                                    ask_price,
                                    qty,
                                    "Trend Surge Buy",
                                )
                                to_buy -= qty

                # Post passive bids aggressively (penny the best bid)
                if to_buy > 0 and best_bid is not None:
                    post_price = min(math.floor(fair_value), best_bid + 1)
                    if best_ask is not None:
                        post_price = min(post_price, best_ask - 1)
                    self.buy(
                        post_price,
                        to_buy,
                        "Trend Passive Buy",
                    )

            # Notice we DO NOT place any sell orders. We don't want to get run over!

        elif is_downtrend:
            # Micro-Downtrend: The price is crashing quickly.
            # ACTION: Stop buying (cancel bids). Sell aggressively to ride the wave.
            if to_sell > 0:
                # Sweep the bids if they are reasonable
                if best_bid is not None and best_bid >= fair_value - self.sweep_offset:
                    for bid_price, bid_vol in sorted(
                        order_depth.buy_orders.items(), reverse=True
                    ):
                        if bid_price >= fair_value - self.sweep_offset and to_sell > 0:
                            qty = min(to_sell, bid_vol)
                            if qty > 0:
                                self.sell(
                                    bid_price,
                                    qty,
                                    "Trend Crash Sell",
                                )
                                to_sell -= qty

                # Post passive asks aggressively (penny the best ask)
                if to_sell > 0 and best_ask is not None:
                    post_price = max(math.ceil(fair_value), best_ask - 1)
                    if best_bid is not None:
                        post_price = max(post_price, best_bid + 1)
                    self.sell(
                        post_price,
                        to_sell,
                        "Trend Passive Sell",
                    )

            # Notice we DO NOT place any buy orders. We don't want to catch a falling knife!

    def to_call_next(self) -> bool:
        # If we placed orders, don't call the fallback.
        # Even if we couldn't place orders (e.g. at position limit), if a trend is active,
        # we still want to suppress the fallback MM to avoid getting run over on the wrong side.
        if self.orders:
            return False
        return not getattr(self, "_trend_active", False)

    def save(self) -> JSON:
        return {
            "history": list(self.history),
            "pricing_data": self.pricing_strategy.save(),
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "history" in data and isinstance(data["history"], list):
                self.history = deque(data["history"], maxlen=self.trend_window)
            if "pricing_data" in data:
                self.pricing_strategy.load(data["pricing_data"])
