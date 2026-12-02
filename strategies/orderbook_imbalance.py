from datamodel import TradingState
from strategies.strategy import Strategy


class OrderbookImbalanceStrategy(Strategy):
    """
    A High-Frequency Strategy that trades purely off the orderbook shape.
    Calculates the imbalance between bid volume and ask volume.
    If the bid volume massively outweighs the ask volume, it indicates strong buying pressure,
    so it buys into the momentum. Conversely, if ask volume is massive, it sells.
    Ideal for use inside a FallbackEnsembleStrategy.
    """

    def __init__(
        self,
        symbol: str,
        buy_threshold: float = 0.8,
        sell_threshold: float = 0.2,
    ):
        super().__init__(symbol)
        self.buy_threshold = (
            buy_threshold  # e.g., 80% of volume is bids -> Buy
        )
        self.sell_threshold = (
            sell_threshold  # e.g., 20% of volume is bids (80% asks) -> Sell
        )

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return

        total_bid_vol = sum(order_depth.buy_orders.values())
        total_ask_vol = sum(
            -vol for vol in order_depth.sell_orders.values()
        )  # Asks are negative

        if total_bid_vol + total_ask_vol == 0:
            return

        # Calculate imbalance (1.0 = all bids, 0.0 = all asks)
        imbalance = total_bid_vol / (total_bid_vol + total_ask_vol)

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid_price = (best_bid + best_ask) / 2.0

        if imbalance > self.buy_threshold and to_buy > 0:
            for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                # Don't sweep too far into the book
                if ask_price <= mid_price + 1:
                    qty = min(to_buy, -ask_vol)
                    if qty > 0:
                        self.buy(
                            ask_price, qty, "Imbalance Buy"
                        )
                        to_buy -= qty

        elif imbalance < self.sell_threshold and to_sell > 0:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                # Don't sweep too far into the book
                if bid_price >= mid_price - 1:
                    qty = min(to_sell, bid_vol)
                    if qty > 0:
                        self.sell(
                            bid_price, qty, "Imbalance Sell"
                        )
                        to_sell -= qty
