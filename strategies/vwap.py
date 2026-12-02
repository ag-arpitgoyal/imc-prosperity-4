from datamodel import TradingState
from strategies.strategy import Strategy, JSON


class VWAPReversionStrategy(Strategy):
    """
    A strategy that calculates the cumulative daily Volume-Weighted Average Price (VWAP)
    using the actual `market_trades` observed at each timestamp.
    It expects prices to revert to the daily VWAP. If the current price drops significantly
    below the VWAP, it buys. If it rises significantly above, it sells.
    """

    def __init__(self, symbol: str, threshold: float = 2.0):
        super().__init__(symbol)
        self.threshold = threshold
        self.cumulative_volume = 0
        self.cumulative_price_volume = 0.0

    def act(self, state: TradingState) -> None:
        # Accumulate volume and price*volume from new market trades
        market_trades = state.market_trades.get(self.symbol, [])
        for trade in market_trades:
            self.cumulative_volume += trade.quantity
            self.cumulative_price_volume += trade.price * trade.quantity

        # We need some volume to calculate a valid VWAP
        if self.cumulative_volume == 0:
            return

        vwap = self.cumulative_price_volume / self.cumulative_volume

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

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # If mid_price is well below VWAP -> undervalued -> buy
        if mid_price < vwap - self.threshold and to_buy > 0:
            for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                if ask_price <= vwap:  # Don't buy above VWAP
                    qty = min(to_buy, -ask_vol)
                    if qty > 0:
                        self.buy(ask_price, qty, "Vwap Reversion Buy")
                        to_buy -= qty

        # If mid_price is well above VWAP -> overvalued -> sell
        elif mid_price > vwap + self.threshold and to_sell > 0:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                if bid_price >= vwap:  # Don't sell below VWAP
                    qty = min(to_sell, bid_vol)
                    if qty > 0:
                        self.sell(bid_price, qty, "Vwap Reversion Sell")
                        to_sell -= qty

    def save(self) -> JSON:
        return {
            "cumulative_volume": self.cumulative_volume,
            "cumulative_price_volume": self.cumulative_price_volume,
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            self.cumulative_volume = data.get("cumulative_volume", 0)
            self.cumulative_price_volume = data.get(
                "cumulative_price_volume", 0.0
            )
