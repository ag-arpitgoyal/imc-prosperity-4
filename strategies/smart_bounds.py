import math
from collections import deque
from datamodel import TradingState
from strategies.strategy import Strategy, PricingStrategy, JSON


class SmartBoundsStrategy(Strategy):
    """
    A bounds-based market maker tailored to ASH_COATED_OSMIUM. Extends the
    BasicBoundsStrategy idea with two additions that the round-2 data analysis
    found alpha in:

    1. Inventory skew on the fair value: FV_eff = FV - skew_per_unit * position.
       When long, FV_eff drops -> we sell more eagerly and buy less eagerly.
       Symmetric on the short side. This recycles inventory faster, which is
       valuable on a stationary asset where holding directional risk is wasted
       capital.

    2. OBI-aware take override: full-book OBI in (+0.5, +1.0] empirically
       precedes a +3.4 tick rise in mid; OBI in (-1.0, -0.5] precedes a -3.2
       tick drop. In those regimes we widen our take threshold by `obi_take_bonus`
       on the favored side (lift more asks when OBI is strongly +, hit more bids
       when OBI is strongly -) and shrink it on the unfavored side to avoid
       getting picked off.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        buy_offset: float = 3.0,
        sell_offset: float = 3.0,
        narrow_buy_offset: float = 1.0,
        narrow_sell_offset: float = 1.0,
        narrow_qty: int = 20,
        skew_per_unit: float = 0.05,
        obi_take_bonus: float = 1.5,
        obi_strong_threshold: float = 0.5,
        pennying: bool = True,
        passive_order_cap: int | None = None,
        inside_spread: bool = False,
    ):
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.buy_offset = float(buy_offset)
        self.sell_offset = float(sell_offset)
        self.narrow_buy_offset = float(narrow_buy_offset)
        self.narrow_sell_offset = float(narrow_sell_offset)
        self.narrow_qty = int(narrow_qty)
        self.skew_per_unit = float(skew_per_unit)
        self.obi_take_bonus = float(obi_take_bonus)
        self.obi_strong_threshold = float(obi_strong_threshold)
        self.pennying = pennying
        self.passive_order_cap = passive_order_cap
        self.inside_spread = inside_spread

    @staticmethod
    def _full_book_obi(order_depth) -> float:
        """Full-book (L1+L2+L3) order-book imbalance in [-1, +1]."""
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return 0.0
        bid_total = sum(abs(v) for v in order_depth.buy_orders.values())
        ask_total = sum(abs(v) for v in order_depth.sell_orders.values())
        if bid_total + ask_total == 0:
            return 0.0

        return (bid_total - ask_total) / (bid_total + ask_total)

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            return

        position = state.position.get(self.symbol, 0)
        fair_value -= self.skew_per_unit * position

        obi = self._full_book_obi(order_depth)
        buy_take_bonus = 0.0
        sell_take_bonus = 0.0
        if obi >= self.obi_strong_threshold:
            buy_take_bonus = self.obi_take_bonus
            sell_take_bonus = -self.obi_take_bonus
        elif obi <= -self.obi_strong_threshold:
            buy_take_bonus = -self.obi_take_bonus
            sell_take_bonus = self.obi_take_bonus

        buy_threshold = math.floor(
            fair_value - self.buy_offset + buy_take_bonus
        )
        sell_threshold = math.ceil(
            fair_value + self.sell_offset - sell_take_bonus
        )
        narrow_buy_threshold = math.floor(fair_value - self.narrow_buy_offset)
        narrow_sell_threshold = math.ceil(fair_value + self.narrow_sell_offset)

        to_buy = self.limit - position
        to_sell = self.limit + position
        narrow_buy_capacity = max(0, self.narrow_qty - position)
        narrow_sell_capacity = max(0, self.narrow_qty + position)

        if order_depth.sell_orders:
            for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                qty = 0
                if ask_price <= buy_threshold:
                    qty = min(to_buy, -ask_vol)
                elif ask_price <= narrow_buy_threshold:
                    qty = min(narrow_buy_capacity, -ask_vol)
                if qty > 0:
                    self.buy(ask_price, qty, "Smart Take Ask")
                    to_buy -= qty
                    narrow_buy_capacity = max(0, narrow_buy_capacity - qty)

        if order_depth.buy_orders:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                qty = 0
                if bid_price >= sell_threshold:
                    qty = min(to_sell, bid_vol)
                elif bid_price >= narrow_sell_threshold:
                    qty = min(narrow_sell_capacity, bid_vol)
                if qty > 0:
                    self.sell(bid_price, qty, "Smart Take Bid")
                    to_sell -= qty
                    narrow_sell_capacity = max(0, narrow_sell_capacity - qty)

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
            if narrow_buy_capacity > 0:
                price = narrow_buy_threshold
                if best_bid is not None and not self.inside_spread:
                    target_bid = best_bid + 1 if self.pennying else best_bid
                    price = min(narrow_buy_threshold, target_bid)
                self.buy(price, min(narrow_buy_capacity, self.passive_order_cap) if self.passive_order_cap else narrow_buy_capacity, "Smart Q Narrow Buy")
                to_buy -= narrow_buy_capacity
            if to_buy > 0:
                price = math.floor(fair_value - self.buy_offset)
                if best_bid is not None and not self.inside_spread:
                    target_bid = best_bid + 1 if self.pennying else best_bid
                    price = min(price, target_bid)
                self.buy(price, min(to_buy, self.passive_order_cap) if self.passive_order_cap else to_buy, "Smart Q Wide Buy")

        if to_sell > 0:
            if narrow_sell_capacity > 0:
                price = narrow_sell_threshold
                if best_ask is not None and not self.inside_spread:
                    target_ask = best_ask - 1 if self.pennying else best_ask
                    price = max(narrow_sell_threshold, target_ask)
                self.sell(price, min(narrow_sell_capacity, self.passive_order_cap) if self.passive_order_cap else narrow_sell_capacity, "Smart Q Narrow Sell")
                to_sell -= narrow_sell_capacity
            if to_sell > 0:
                price = math.ceil(fair_value + self.sell_offset)
                if best_ask is not None and not self.inside_spread:
                    target_ask = best_ask - 1 if self.pennying else best_ask
                    price = max(price, target_ask)
                self.sell(price, min(to_sell, self.passive_order_cap) if self.passive_order_cap else to_sell, "Smart Q Wide Sell")

    def save(self) -> JSON:
        return self.pricing_strategy.save()

    def load(self, data: JSON) -> None:
        self.pricing_strategy.load(data)
