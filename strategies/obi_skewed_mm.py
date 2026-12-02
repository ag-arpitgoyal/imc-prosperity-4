import math
from collections import deque
from datamodel import TradingState
from strategies.strategy import Strategy, JSON


class OBISkewedMarketMakingStrategy(Strategy):
    """
    A specialized Market Making strategy that uses Order Book Imbalance (OBI)
    and a rolling Z-Score to skew quotes, while strictly managing inventory.
    Designed for mean-reverting, range-bound assets with wide spreads.
    """

    def __init__(
        self,
        symbol: str,
        window_size: int = 50,
        z_threshold: float = 1.0,
        obi_buy_threshold: float = 0.7,
        obi_sell_threshold: float = 0.3,
        inventory_extreme: float = 0.7,
    ):
        super().__init__(symbol)
        self.window_size = window_size
        self.z_threshold = z_threshold
        self.obi_buy_threshold = obi_buy_threshold
        self.obi_sell_threshold = obi_sell_threshold
        self.inventory_extreme = inventory_extreme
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

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        if len(self.history) < self.window_size // 2:
            # Fallback to simple passive quoting if not enough data is accumulated yet
            if to_buy > 0:
                self.buy(best_bid, to_buy, "Initial Mm Buy")
            if to_sell > 0:
                self.sell(best_ask, to_sell, "Initial Mm Sell")
            return

        # 1. Calculate Z-Score
        mean = sum(self.history) / len(self.history)
        variance = sum((p - mean) ** 2 for p in self.history) / len(
            self.history
        )
        std_dev = max(math.sqrt(variance), 1.0)  # Prevent division by zero
        z_score = (mid_price - mean) / std_dev

        # 2. Calculate Order Book Imbalance (OBI)
        total_bid_vol = sum(order_depth.buy_orders.values())
        total_ask_vol = sum(
            abs(vol) for vol in order_depth.sell_orders.values()
        )
        total_vol = total_bid_vol + total_ask_vol
        obi = total_bid_vol / total_vol if total_vol > 0 else 0.5

        # Determine Baseline Quotes (Centered around the Mean)
        # Quoting around the mean ensures taker bots actually hit our orders.
        spread_half = 2.0
        target_bid = math.floor(mean - spread_half)
        target_ask = math.ceil(mean + spread_half)

        # 3. Evaluate Signals (Alpha)
        is_bullish = (
            z_score < -self.z_threshold and obi > self.obi_buy_threshold
        )
        is_bearish = (
            z_score > self.z_threshold and obi < self.obi_sell_threshold
        )

        if is_bullish:
            # Quote aggressively on the Bid (step up towards mean), widen the Ask to avoid selling
            target_bid = math.floor(mean - spread_half + 1)
            target_ask = math.ceil(mean + spread_half + 2)
        elif is_bearish:
            # Quote aggressively on the Ask (step down towards mean), pull the Bid back
            target_ask = math.ceil(mean + spread_half - 1)
            target_bid = math.floor(mean - spread_half - 2)

        # 4. Inventory Management (Risk Control - Overrides Signals)
        inv_ratio = position / self.limit

        # Apply a continuous inventory skew to the target prices
        inventory_skew = inv_ratio * 2.0
        target_bid -= inventory_skew
        target_ask -= inventory_skew

        target_bid = round(target_bid)
        target_ask = round(target_ask)

        if inv_ratio > self.inventory_extreme:
            # Holding too much long inventory -> Flatten near fair value
            target_bid = None
            target_ask = math.floor(mean - 1)
        elif inv_ratio < -self.inventory_extreme:
            # Holding too much short inventory -> Flatten near fair value
            target_ask = None
            target_bid = math.ceil(mean + 1)

        # Prevent passively crossing the actual order book
        if target_bid is not None and target_bid >= best_ask:
            target_bid = best_ask - 1
        if target_ask is not None and target_ask <= best_bid:
            target_ask = best_bid + 1

        # Prevent our own quotes from crossing each other
        if (
            target_bid is not None
            and target_ask is not None
            and target_bid >= target_ask
        ):
            target_bid = target_ask - 1

        # 5. Place Quotes
        if to_buy > 0 and target_bid is not None:
            self.buy(
                target_bid,
                to_buy,
                "Obi Skew Buy",
            )

        if to_sell > 0 and target_ask is not None:
            self.sell(
                target_ask,
                to_sell,
                "Obi Skew Sell",
            )

    def save(self) -> JSON:
        return list(self.history)

    def load(self, data: JSON) -> None:
        if isinstance(data, list):
            self.history = deque(data, maxlen=self.window_size)
