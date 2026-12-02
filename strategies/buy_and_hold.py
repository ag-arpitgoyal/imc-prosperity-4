import math
from datamodel import TradingState
from strategies.strategy import Strategy, JSON
from strategies.market_making import PricingStrategy


class BuyAndHoldStrategy(Strategy):
    """
    An Opportunistic Accumulation strategy that uses a dynamic Fair Value.
    It aggressively sweeps the market on start to gain a full max position.
    Once full, it transitions to a penny-pinching mode:
    - It sells in small, laddered quantities at configurable offsets above the FV
      (e.g., fv+5, fv+10, fv+15, fv+20).
    - It continuously recovers sold inventory by aggressively pennying the bid
      whenever the price drops below the FV (fv - buy_edge).
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        sell_ladder: list[tuple[float, int]] = [
            (5.0, 1),
            (10.0, 1),
            (15.0, 1),
            (20.0, 2),
        ],
        buy_edge: float = 1.0,
        passive_order_cap: int | None = None,
        initial_delta: int = 1,
        pennying: bool = True,
    ):
        """
        :param sell_ladder: A list of (offset_from_fv, quantity) pairs.
        :param buy_edge: The required discount from FV to buy/recover inventory.
        :param passive_order_cap: The maximum volume of a single passive penny-pinching order during accumulation.
        :param initial_delta: How many ticks above the best bid to place passive orders during initial accumulation.
        :param pennying: Whether to aggressively step in front of the market (True) or join the existing best prices (False).
        """
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.sell_ladder = sell_ladder
        self.buy_edge = buy_edge
        self.passive_order_cap = passive_order_cap
        self.initial_delta = initial_delta
        self.pennying = pennying
        self.initial_accumulation_done = False

    def act(self, state: TradingState) -> None:
        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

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

        fair_value = self.pricing_strategy.get_price(state)

        # 0. Initial Aggressive Accumulation Phase
        # We want to gain a big position initially before we start penny-pinching.
        if not self.initial_accumulation_done:
            if to_buy > 0:
                # Take only the best ask, do not sweep the entire book
                if order_depth.sell_orders and best_ask is not None:
                    ask_vol = order_depth.sell_orders[best_ask]
                    qty = min(to_buy, -ask_vol)
                    if qty > 0:
                        self.buy(
                            best_ask,
                            qty,
                            "Initial Accumulation Take Best Ask",
                        )
                        to_buy -= qty

                # If we still need to buy more, ladder our passive orders
                if to_buy > 0:
                    chunk1 = to_buy // 3
                    chunk2 = (to_buy - chunk1) // 2
                    chunk3 = to_buy - chunk1 - chunk2

                    if self.passive_order_cap is not None:
                        chunk1 = min(chunk1, self.passive_order_cap)
                        chunk2 = min(chunk2, self.passive_order_cap)
                        chunk3 = min(chunk3, self.passive_order_cap)

                    prices_to_quote = []

                    if best_ask is not None:
                        p1 = best_ask - 1
                        if best_bid is not None:
                            p1 = max(p1, best_bid + self.initial_delta)
                        prices_to_quote.append((p1, chunk1))

                        p2 = best_ask - 2
                        if best_bid is not None:
                            p2 = max(p2, best_bid + self.initial_delta)
                        prices_to_quote.append((p2, chunk2))
                    elif best_bid is not None:
                        prices_to_quote.append((best_bid + self.initial_delta, chunk1 + chunk2))

                    if fair_value is not None:
                        p3 = math.floor(fair_value)
                        prices_to_quote.append((p3, chunk3))
                    elif best_bid is not None:
                        prices_to_quote.append((best_bid, chunk3))
                    elif best_ask is not None:
                        prices_to_quote.append((best_ask - 1, chunk3))

                    # Deduplicate prices and aggregate quantities
                    price_qty_map = {}
                    for p, q in prices_to_quote:
                        if q > 0:
                            price_qty_map[p] = price_qty_map.get(p, 0) + q

                    # Ensure aggregated quantities don't exceed the cap if two chunks map to the same price
                    for p, q in price_qty_map.items():
                        final_qty = q
                        if self.passive_order_cap is not None:
                            final_qty = min(final_qty, self.passive_order_cap)

                        if final_qty > 0:
                            self.buy(
                                p,
                                final_qty,
                                "Initial Accumulation Passive",
                            )

                # Return immediately so we don't accidentally send sell orders
                # in the same tick before our buys are filled.
                return
            else:
                # We have reached max capacity!
                self.initial_accumulation_done = True

        # Now we are in the Penny-Pinching Phase
        if fair_value is None:
            return

        # 1. Sell Ladder Logic
        # We try to sell inventory at laddered offsets above the fair value.
        sell_capacity = position
        if sell_capacity > 0:
            for offset, qty in self.sell_ladder:
                qty_to_sell = min(sell_capacity, qty)
                if qty_to_sell <= 0:
                    continue

                target_sell_price = fair_value + offset

                # Active Selling (Take Liquidity)
                if best_bid is not None and best_bid >= target_sell_price:
                    for bid_price, bid_vol in sorted(
                        order_depth.buy_orders.items(), reverse=True
                    ):
                        if bid_price >= target_sell_price and qty_to_sell > 0:
                            trade_qty = min(qty_to_sell, bid_vol)
                            if trade_qty > 0:
                                self.sell(
                                    bid_price,
                                    trade_qty,
                                    "Ladder Sell Hit Bid",
                                )
                                qty_to_sell -= trade_qty
                                sell_capacity -= trade_qty

                # Passive Selling (Provide Liquidity)
                if qty_to_sell > 0:
                    # Post at target sell price, but penny the best ask if it's better
                    post_price = math.ceil(target_sell_price)
                    if best_ask is not None:
                        target_ask = best_ask - 1 if self.pennying else best_ask
                        post_price = max(post_price, target_ask)
                        # Make sure we don't cross the spread
                        if best_bid is not None:
                            post_price = max(post_price, best_bid + 1)

                    self.sell(
                        post_price,
                        qty_to_sell,
                        "Ladder Sell Passive",
                    )
                    sell_capacity -= qty_to_sell

        # 2. Opportunistic Buyback Logic
        # We are willing to pay anything <= fv - buy_edge to accumulate or recover inventory.
        if to_buy > 0:
            target_buy_price = fair_value - self.buy_edge

            # Active Buying (Take Liquidity)
            if best_ask is not None and best_ask <= target_buy_price:
                for ask_price, ask_vol in sorted(
                    order_depth.sell_orders.items()
                ):
                    if ask_price <= target_buy_price and to_buy > 0:
                        trade_qty = min(to_buy, -ask_vol)
                        if trade_qty > 0:
                            self.buy(
                                ask_price,
                                trade_qty,
                                "Opportunistic Buy Hit Ask",
                            )
                            to_buy -= trade_qty

            # Passive Buying (Provide Liquidity)
            if to_buy > 0:
                # Post at target buy price, but penny the best bid if it's better
                post_price = math.floor(target_buy_price)
                if best_bid is not None:
                    target_bid = best_bid + 1 if self.pennying else best_bid
                    post_price = min(post_price, target_bid)
                    # Make sure we don't cross the spread
                    if best_ask is not None:
                        post_price = min(post_price, best_ask - 1)

                self.buy(
                    post_price,
                    to_buy,
                    "Opportunistic Buy Passive",
                )

    def save(self) -> JSON:
        return {
            "initial_accumulation_done": self.initial_accumulation_done,
            "pricing_data": self.pricing_strategy.save(),
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            self.initial_accumulation_done = data.get(
                "initial_accumulation_done", False
            )
            if "pricing_data" in data:
                self.pricing_strategy.load(data["pricing_data"])
