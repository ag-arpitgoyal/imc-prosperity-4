from datamodel import TradingState
from strategies.strategy import Strategy, PricingStrategy


class CarpetStrategy(Strategy):
    """
    A strategy that quotes at all prices within a specified range from the mid price.
    By default, it quotes at all prices within 1000 ticks of the mid price with volume 1.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        range_limit: int = 1000,
        volume: int = 1,
    ):
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.range_limit = range_limit
        self.volume = volume

    def act(self, state: TradingState) -> None:
        mid_price = self.pricing_strategy.get_price(state)
        if mid_price is None:
            return

        # Use the integer representation of the mid price as our anchor
        anchor_price = round(mid_price)

        # Quote at all prices within the range_limit from the anchor price
        # We place buy orders below the anchor and sell orders above the anchor
        for offset in range(1, self.range_limit + 1):
            buy_price = anchor_price - offset
            if buy_price > 0:
                self.buy(buy_price, self.volume, f"carpet_buy_{offset}")

            sell_price = anchor_price + offset
            self.sell(sell_price, self.volume, f"carpet_sell_{offset}")

    def save(self):
        return self.pricing_strategy.save()

    def load(self, data):
        self.pricing_strategy.load(data)
