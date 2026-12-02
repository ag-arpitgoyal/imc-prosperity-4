from datamodel import TradingState
from strategies.strategy import Strategy, JSON


class DebugBuyStrategy(Strategy):
    """
    A simple debug strategy that buys exactly 1 unit of the asset on the very first
    available opportunity and then does absolutely nothing for the rest of the simulation.

    This is extremely useful in IMC Prosperity for "forcing" an asset to appear on your
    PnL and Trades graphs in the visualizer so you can study its internal fair price
    and price action without the noise of an active trading algorithm.
    """

    def __init__(self, symbol: str):
        super().__init__(symbol)
        self.has_bought = False

    def act(self, state: TradingState) -> None:
        # If we already bought our 1 unit, do nothing forever.
        if self.has_bought:
            return

        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        # Sweep the absolute best ask for exactly 1 unit
        if order_depth.sell_orders:
            best_ask = min(order_depth.sell_orders.keys())
            self.buy(best_ask, 1, "Debug Initial Buy")
            self.has_bought = True

    def save(self) -> JSON:
        return self.has_bought

    def load(self, data: JSON) -> None:
        if isinstance(data, bool):
            self.has_bought = data
