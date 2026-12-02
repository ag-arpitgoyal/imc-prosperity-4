import math
from collections import deque
from datamodel import TradingState
from strategies.strategy import Strategy, JSON


class PairsTradingStrategy(Strategy):
    """
    A Statistical Arbitrage (Pairs Trading) Strategy.
    Trades the primary `symbol` based on its price relative to a `paired_symbol`.
    Calculates the spread: Spread = Price(symbol) - (Price(paired_symbol) * hedge_ratio).
    It maintains a rolling mean and standard deviation of this spread.
    If the spread is exceptionally high (Z-Score > entry_z), it sells the primary symbol.
    If the spread is exceptionally low (Z-Score < -entry_z), it buys the primary symbol.

    Note: To complete the pair, you should run a mirrored strategy on the `paired_symbol`.
    """

    def __init__(
        self,
        symbol: str,
        paired_symbol: str,
        hedge_ratio: float = 1.0,
        window_size: int = 50,
        entry_z: float = 2.0,
    ):
        super().__init__(symbol)
        self.paired_symbol = paired_symbol
        self.hedge_ratio = hedge_ratio
        self.window_size = window_size
        self.entry_z = entry_z
        self.spread_history = deque(maxlen=window_size)

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        paired_depth = state.order_depths.get(self.paired_symbol)

        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return
        if (
            not paired_depth
            or not paired_depth.buy_orders
            or not paired_depth.sell_orders
        ):
            return

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid_price = (best_bid + best_ask) / 2.0

        paired_best_bid = max(paired_depth.buy_orders.keys())
        paired_best_ask = min(paired_depth.sell_orders.keys())
        paired_mid_price = (paired_best_bid + paired_best_ask) / 2.0

        # Calculate current spread
        spread = mid_price - (paired_mid_price * self.hedge_ratio)
        self.spread_history.append(spread)

        if len(self.spread_history) < self.window_size // 2:
            return

        mean_spread = sum(self.spread_history) / len(self.spread_history)
        variance = sum(
            (s - mean_spread) ** 2 for s in self.spread_history
        ) / len(self.spread_history)
        std_dev = math.sqrt(variance)

        if std_dev == 0:
            std_dev = 1.0

        z_score = (spread - mean_spread) / std_dev

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # If spread is too low, our symbol is undervalued relative to the pair -> Buy
        if z_score < -self.entry_z and to_buy > 0:
            for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                # Buy up to a reasonable price
                if ask_price <= mid_price + 2:
                    qty = min(to_buy, -ask_vol)
                    if qty > 0:
                        self.buy(
                            ask_price,
                            qty,
                            "Pairs Trade Buy",
                        )
                        to_buy -= qty

        # If spread is too high, our symbol is overvalued relative to the pair -> Sell
        elif z_score > self.entry_z and to_sell > 0:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                # Sell down to a reasonable price
                if bid_price >= mid_price - 2:
                    qty = min(to_sell, bid_vol)
                    if qty > 0:
                        self.sell(
                            bid_price,
                            qty,
                            "Pairs Trade Sell",
                        )
                        to_sell -= qty

    def save(self) -> JSON:
        return list(self.spread_history)

    def load(self, data: JSON) -> None:
        if isinstance(data, list):
            self.spread_history = deque(data, maxlen=self.window_size)
