from datamodel import TradingState
from strategies.strategy import Strategy


class EmptyBookProbeStrategy(Strategy):
    """
    Strategy that detects when one side of the order book is empty and places
    trades at given outrageous prices on that side with the maximum possible 
    quantity respecting position limits.
    """

    def __init__(
        self,
        symbol: str,
        outrageous_buy_price: int,
        outrageous_sell_price: int,
    ):
        super().__init__(symbol)
        self.outrageous_buy_price = outrageous_buy_price
        self.outrageous_sell_price = outrageous_sell_price

    def act(self, state: TradingState) -> None:
        position = state.position.get(self.symbol, 0)
        order_depth = state.order_depths.get(self.symbol)
        
        if not order_depth:
            return

        # If the ASK side (sell_orders) is empty, buyers have no one to buy from.
        # Bots might market buy at outrageous prices, so we provide liquidity
        # by placing a SELL order at our outrageous_sell_price with max volume.
        if len(order_depth.sell_orders) == 0:
            qty_to_sell = self.limit + position
            if qty_to_sell > 0:
                self.sell(self.outrageous_sell_price, qty_to_sell, tag="empty_ask_probe")

        # If the BID side (buy_orders) is empty, sellers have no one to sell to.
        # Bots might market sell at outrageous prices, so we provide liquidity
        # by placing a BUY order at our outrageous_buy_price with max volume.
        if len(order_depth.buy_orders) == 0:
            qty_to_buy = self.limit - position
            if qty_to_buy > 0:
                self.buy(self.outrageous_buy_price, qty_to_buy, tag="empty_bid_probe")
