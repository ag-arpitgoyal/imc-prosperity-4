from datamodel import TradingState
from strategies.strategy import Strategy, PricingStrategy


class LiquidityProbeStrategy(Strategy):
    """
    A debug strategy designed to probe the orderbook liquidity and test fill rates.
    It constantly places a limit order at a configurable offset from the
    current best bid or best ask with maximum possible volume.
    """

    def __init__(self, symbol: str, side: str = "buy", offset: int = 1):
        """
        :param symbol: The asset symbol.
        :param side: "buy" to probe the bid side, "sell" to probe the ask side.
        :param offset: The price offset relative to the best price (e.g., 1 for best_bid + 1).
        """
        super().__init__(symbol)
        self.side = side.lower()
        self.offset = offset

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        position = state.position.get(self.symbol, 0)

        # Square off existing position at the best price in the opposite direction
        if position > 0:
            best_ask = (
                min(order_depth.sell_orders.keys())
                if order_depth.sell_orders
                else None
            )
            if best_ask is not None:
                self.sell(best_ask, position, "Square off long at best ask")
            else:
                best_bid = (
                    max(order_depth.buy_orders.keys())
                    if order_depth.buy_orders
                    else None
                )
                if best_bid is not None:
                    self.sell(best_bid, position, "Square off long fallback")
            return
        elif position < 0:
            best_bid = (
                max(order_depth.buy_orders.keys())
                if order_depth.buy_orders
                else None
            )
            if best_bid is not None:
                self.buy(best_bid, -position, "Square off short at best bid")
            else:
                best_ask = (
                    min(order_depth.sell_orders.keys())
                    if order_depth.sell_orders
                    else None
                )
                if best_ask is not None:
                    self.buy(best_ask, -position, "Square off short fallback")
            return

        if self.side == "buy":
            to_buy = self.limit - position
            if to_buy > 0:
                best_bid = (
                    max(order_depth.buy_orders.keys())
                    if order_depth.buy_orders
                    else None
                )
                if best_bid is not None:
                    price = best_bid + self.offset
                    self.buy(price, to_buy, "Probe Buy Best Bid")
                else:
                    # Fallback if book is empty
                    best_ask = (
                        min(order_depth.sell_orders.keys())
                        if order_depth.sell_orders
                        else 10000
                    )
                    self.buy(best_ask - 1, to_buy, "Probe Buy Empty Book")

        elif self.side == "sell":
            to_sell = self.limit + position
            if to_sell > 0:
                best_ask = (
                    min(order_depth.sell_orders.keys())
                    if order_depth.sell_orders
                    else None
                )
                if best_ask is not None:
                    price = best_ask - self.offset
                    self.sell(price, to_sell, "Probe Sell Best Ask")
                else:
                    # Fallback if book is empty
                    best_bid = (
                        max(order_depth.buy_orders.keys())
                        if order_depth.buy_orders
                        else 0
                    )
                    self.sell(best_bid + 1, to_sell, "Probe Sell Empty Book")


class AbsoluteLiquidityProbeStrategy(Strategy):
    """
    A debug strategy designed to probe the orderbook liquidity at a specific
    absolute price. It places a limit order at the configured price with
    maximum possible volume.
    """

    def __init__(self, symbol: str, side: str, price: int):
        """
        :param symbol: The asset symbol.
        :param side: "buy" to probe the bid side, "sell" to probe the ask side.
        :param price: The absolute price to probe at.
        """
        super().__init__(symbol)
        self.side = side.lower()
        self.price = price

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        position = state.position.get(self.symbol, 0)

        # Square off existing position at the best price in the opposite direction
        if position > 0:
            best_ask = (
                min(order_depth.sell_orders.keys())
                if order_depth.sell_orders
                else None
            )
            if best_ask is not None:
                self.sell(best_ask, position, "Square off long at best ask")
            else:
                best_bid = (
                    max(order_depth.buy_orders.keys())
                    if order_depth.buy_orders
                    else None
                )
                if best_bid is not None:
                    self.sell(best_bid, position, "Square off long fallback")
            return
        elif position < 0:
            best_bid = (
                max(order_depth.buy_orders.keys())
                if order_depth.buy_orders
                else None
            )
            if best_bid is not None:
                self.buy(best_bid, -position, "Square off short at best bid")
            else:
                best_ask = (
                    min(order_depth.sell_orders.keys())
                    if order_depth.sell_orders
                    else None
                )
                if best_ask is not None:
                    self.buy(best_ask, -position, "Square off short fallback")
            return

        if self.side == "buy":
            to_buy = self.limit - position
            if to_buy > 0:
                self.buy(
                    self.price, to_buy, f"Absolute Probe Buy @ {self.price}"
                )

        elif self.side == "sell":
            to_sell = self.limit + position
            if to_sell > 0:
                self.sell(
                    self.price, to_sell, f"Absolute Probe Sell @ {self.price}"
                )


class FairValueLiquidityProbeStrategy(Strategy):
    """
    A debug strategy designed to probe the orderbook liquidity at an offset
    from the fair value provided by a PricingStrategy with maximum possible
    volume.
    """

    def __init__(
        self,
        symbol: str,
        side: str,
        offset: int,
        pricing_strategy: PricingStrategy,
    ):
        """
        :param symbol: The asset symbol.
        :param side: "buy" to probe the bid side, "sell" to probe the ask side.
        :param offset: The price offset relative to the fair value.
        :param pricing_strategy: The pricing strategy to use to get the fair value.
        """
        super().__init__(symbol)
        self.side = side.lower()
        self.offset = offset
        self.pricing_strategy = pricing_strategy

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            return

        fair_value = round(fair_value)

        position = state.position.get(self.symbol, 0)

        # Square off existing position at the best price in the opposite direction
        if position > 0:
            best_ask = (
                min(order_depth.sell_orders.keys())
                if order_depth.sell_orders
                else None
            )
            if best_ask is not None:
                self.sell(best_ask, position, "Square off long at best ask")
            else:
                best_bid = (
                    max(order_depth.buy_orders.keys())
                    if order_depth.buy_orders
                    else None
                )
                if best_bid is not None:
                    self.sell(best_bid, position, "Square off long fallback")
            return
        elif position < 0:
            best_bid = (
                max(order_depth.buy_orders.keys())
                if order_depth.buy_orders
                else None
            )
            if best_bid is not None:
                self.buy(best_bid, -position, "Square off short at best bid")
            else:
                best_ask = (
                    min(order_depth.sell_orders.keys())
                    if order_depth.sell_orders
                    else None
                )
                if best_ask is not None:
                    self.buy(best_ask, -position, "Square off short fallback")
            return

        if self.side == "buy":
            to_buy = self.limit - position
            if to_buy > 0:
                price = fair_value + self.offset
                self.buy(price, to_buy, f"FV Probe Buy @ {price}")

        elif self.side == "sell":
            to_sell = self.limit + position
            if to_sell > 0:
                price = fair_value - self.offset
                self.sell(price, to_sell, f"FV Probe Sell @ {price}")

    def save(self):
        return self.pricing_strategy.save()

    def load(self, data):
        self.pricing_strategy.load(data)
