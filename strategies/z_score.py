import math
from collections import deque
from datamodel import TradingState
from strategies.strategy import Strategy, JSON


class ZScoreStrategy(Strategy):
    """
    A Statistical Arbitrage Strategy based on the Z-Score of the price.
    Calculates a rolling mean and standard deviation.
    Buys when the Z-Score is extremely negative (undervalued).
    Sells when the Z-Score is extremely positive (overvalued).
    Optionally closes positions when the Z-Score reverts near zero.

    *Safeguarded*: Only takes liquidity at the best bid/ask to prevent
    accidentally sweeping the orderbook and ruining the average execution price
    on highly volatile assets.
    """

    def __init__(
        self,
        symbol: str,
        window_size: int = 50,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
    ):
        super().__init__(symbol)
        self.window_size = window_size
        self.entry_z = entry_z
        self.exit_z = exit_z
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

        if len(self.history) < self.window_size // 2:
            return

        mean = sum(self.history) / len(self.history)
        variance = sum((p - mean) ** 2 for p in self.history) / len(
            self.history
        )
        std_dev = math.sqrt(variance)

        if std_dev == 0:
            std_dev = 1.0

        z_score = (mid_price - mean) / std_dev

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # Entry logic: Exceptionally low
        if z_score < -self.entry_z and to_buy > 0:
            # SAFEGUARD: Only take the best available ask. Do not sweep the book.
            # Sweeping the book on a volatile asset ruins the entry price.
            best_ask_vol = -order_depth.sell_orders[best_ask]
            qty = min(to_buy, best_ask_vol)
            if best_ask <= mean - 2:
                self.buy(
                    best_ask, qty, "Z Score Entry Long"
                )

        # Entry logic: Exceptionally high
        elif z_score > self.entry_z and to_sell > 0:
            # SAFEGUARD: Only take the best available bid.
            best_bid_vol = order_depth.buy_orders[best_bid]
            qty = min(to_sell, best_bid_vol)
            if best_bid >= mean + 2:
                self.sell(
                    best_bid, qty, "Z Score Entry Short"
                )

        # Exit logic: Reverting from low (Close Long)
        elif position > 0 and z_score > -self.exit_z:
            best_bid_vol = order_depth.buy_orders[best_bid]
            qty_to_close = min(position, best_bid_vol)
            # Ensure we are actually exiting in profit or safely near the mean
            if qty_to_close > 0 and best_bid >= mean - 2:
                self.sell(
                    best_bid,
                    qty_to_close,
                    "Z Score Exit Long",
                )

        # Exit logic: Reverting from high (Close Short)
        elif position < 0 and z_score < self.exit_z:
            best_ask_vol = -order_depth.sell_orders[best_ask]
            qty_to_close = min(-position, best_ask_vol)
            if qty_to_close > 0 and best_ask <= mean + 2:
                self.buy(
                    best_ask,
                    qty_to_close,
                    "Z Score Exit Short",
                )

    def save(self) -> JSON:
        return list(self.history)

    def load(self, data: JSON) -> None:
        if isinstance(data, list):
            self.history = deque(data, maxlen=self.window_size)
