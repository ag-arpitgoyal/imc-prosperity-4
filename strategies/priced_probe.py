import math
from datamodel import TradingState
from strategies.strategy import Strategy, JSON
from strategies.market_making import PricingStrategy


class PricedProbeStrategy(Strategy):
    """
    A debug strategy designed to probe the orderbook liquidity and test fill rates
    at a dynamic price dictated by a provided PricingStrategy.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        side: str = "buy",
        qty: int = 1,
        activation_timestamp: int = 0,
    ):
        """
        :param symbol: The asset symbol.
        :param pricing_strategy: The pricing model to generate the target price.
        :param side: "buy" or "sell".
        :param qty: The quantity to probe with.
        :param activation_timestamp: The tick to start trading at.
        """
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.side = side.lower()
        self.qty = qty
        self.activation_timestamp = activation_timestamp

    def act(self, state: TradingState) -> None:
        fair_value = self.pricing_strategy.get_price(state)

        if state.timestamp < self.activation_timestamp:
            return

        if fair_value is None:
            return

        position = state.position.get(self.symbol, 0)

        if self.side == "buy":
            to_buy = self.limit - position
            if to_buy > 0:
                trade_qty = min(to_buy, self.qty)
                price = math.floor(fair_value)
                self.buy(price, trade_qty, f"priced_probe_buy_fv_{price}")
        elif self.side == "sell":
            to_sell = self.limit + position
            if to_sell > 0:
                trade_qty = min(to_sell, self.qty)
                price = math.ceil(fair_value)
                self.sell(price, trade_qty, f"priced_probe_sell_fv_{price}")

    def save(self) -> JSON:
        return self.pricing_strategy.save()

    def load(self, data: JSON) -> None:
        self.pricing_strategy.load(data)
