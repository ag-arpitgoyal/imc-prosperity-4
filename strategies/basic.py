import math
from datamodel import TradingState
from strategies.strategy import Strategy, PricingStrategy, JSON


class BasicBoundsStrategy(Strategy):
    """
    A two-tiered bounds-based strategy using a dynamic fair value.
    Trades a large quantity at wide offsets from fair value.
    Trades a smaller quantity at narrower offsets from fair value
    to capture regular traffic when the market is less volatile.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        buy_offset: float = 10.0,
        sell_offset: float = 10.0,
        narrow_buy_offset: float = 5.0,
        narrow_sell_offset: float = 5.0,
        narrow_qty: int = 1,
    ):
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.buy_offset = buy_offset
        self.sell_offset = sell_offset
        self.narrow_buy_offset = narrow_buy_offset
        self.narrow_sell_offset = narrow_sell_offset
        self.narrow_qty = narrow_qty

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            return

        buy_threshold = math.floor(fair_value - self.buy_offset)
        sell_threshold = math.ceil(fair_value + self.sell_offset)
        narrow_buy_threshold = math.floor(fair_value - self.narrow_buy_offset)
        narrow_sell_threshold = math.ceil(fair_value + self.narrow_sell_offset)

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # Capacity specifically reserved for the narrow bounds
        narrow_buy_capacity = max(0, self.narrow_qty - position)
        narrow_sell_capacity = max(0, self.narrow_qty + position)

        # 1. Take available liquidity if it's already crossing our bounds
        if order_depth.sell_orders:
            for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                qty_to_take = 0
                if ask_price <= buy_threshold:
                    qty_to_take = min(to_buy, -ask_vol)
                elif ask_price <= narrow_buy_threshold:
                    qty_to_take = min(narrow_buy_capacity, -ask_vol)

                if qty_to_take > 0:
                    self.buy(
                        ask_price, qty_to_take, "Taking Ask"
                    )
                    to_buy -= qty_to_take
                    narrow_buy_capacity = max(
                        0, narrow_buy_capacity - qty_to_take
                    )

        if order_depth.buy_orders:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                qty_to_take = 0
                if bid_price >= sell_threshold:
                    qty_to_take = min(to_sell, bid_vol)
                elif bid_price >= narrow_sell_threshold:
                    qty_to_take = min(narrow_sell_capacity, bid_vol)

                if qty_to_take > 0:
                    self.sell(
                        bid_price,
                        qty_to_take,
                        "Taking Bid",
                    )
                    to_sell -= qty_to_take
                    narrow_sell_capacity = max(
                        0, narrow_sell_capacity - qty_to_take
                    )

        # 2. Provide passive liquidity at our target bounds (or better)
        # We penny the best bid/ask to get a better price if the market has drifted past our bounds.
        best_bid = (
            max(order_depth.buy_orders.keys())
            if order_depth.buy_orders
            else None
        )
        best_ask = (
            min(order_depth.sell_orders.keys())
            if order_depth.sell_orders
            else None
        )

        if to_buy > 0:
            # Quote narrow bounds first
            if narrow_buy_capacity > 0:
                narrow_price = narrow_buy_threshold
                if best_bid is not None:
                    narrow_price = min(narrow_buy_threshold, best_bid + 1)
                # Ensure we don't cross the spread
                if best_ask is not None:
                    narrow_price = min(narrow_price, best_ask - 1)

                self.buy(
                    narrow_price,
                    narrow_buy_capacity,
                    "Passive Narrow Buy",
                )
                to_buy -= narrow_buy_capacity

            # Quote the remainder at wide bounds
            if to_buy > 0:
                wide_price = buy_threshold
                if best_bid is not None:
                    wide_price = min(buy_threshold, best_bid + 1)
                if best_ask is not None:
                    wide_price = min(wide_price, best_ask - 1)

                self.buy(wide_price, to_buy, "Passive Wide Buy")

        if to_sell > 0:
            # Quote narrow bounds first
            if narrow_sell_capacity > 0:
                narrow_price = narrow_sell_threshold
                if best_ask is not None:
                    narrow_price = max(narrow_sell_threshold, best_ask - 1)
                # Ensure we don't cross the spread
                if best_bid is not None:
                    narrow_price = max(narrow_price, best_bid + 1)

                self.sell(
                    narrow_price,
                    narrow_sell_capacity,
                    "Passive Narrow Sell",
                )
                to_sell -= narrow_sell_capacity

            # Quote the remainder at wide bounds
            if to_sell > 0:
                wide_price = sell_threshold
                if best_ask is not None:
                    wide_price = max(sell_threshold, best_ask - 1)
                if best_bid is not None:
                    wide_price = max(wide_price, best_bid + 1)

                self.sell(
                    wide_price, to_sell, "Passive Wide Sell"
                )

    def save(self) -> JSON:
        return self.pricing_strategy.save()

    def load(self, data: JSON) -> None:
        self.pricing_strategy.load(data)
