from strategies.strategy import limits
import math
import json
from datamodel import (
    TradingState,
    Order,
    Listing,
    ProsperityEncoder,
    Symbol,
    Observation,
    Trade,
    OrderDepth,
)
from abc import abstractmethod
from collections import deque
from typing import TypeAlias, Any

JSON: TypeAlias = (
    dict[str, "JSON"] | list["JSON"] | str | int | float | bool | None
)

limits = {}
strategies = {}


class Logger:
    def __init__(self) -> None:
        self.logs = ""
        self.max_log_length = 3750

    def print(self, *objects: Any, sep: str = " ", end: str = "\n") -> None:
        self.logs += sep.join(map(str, objects)) + end

    def flush(
        self,
        state: TradingState,
        orders: dict[Symbol, list[Order]],
        conversions: int,
        trader_data: str,
    ) -> None:
        base_length = len(
            self.to_json(
                [
                    self.compress_state(state, ""),
                    self.compress_orders(orders),
                    conversions,
                    "",
                    "",
                ]
            )
        )

        # We truncate state.traderData, trader_data, and self.logs to the same max. length to fit the log limit
        max_item_length = (self.max_log_length - base_length) // 3

        logs_to_flush = self.truncate(self.logs, max_item_length)

        print(
            self.to_json(
                [
                    self.compress_state(
                        state, self.truncate(state.traderData, max_item_length)
                    ),
                    self.compress_orders(orders),
                    conversions,
                    self.truncate(trader_data, max_item_length),
                    logs_to_flush,
                ]
            )
        )

        if logs_to_flush:
            print(logs_to_flush)

        self.logs = ""

    def compress_state(
        self, state: TradingState, trader_data: str
    ) -> list[Any]:
        return [
            state.timestamp,
            trader_data,
            self.compress_listings(state.listings),
            self.compress_order_depths(state.order_depths),
            self.compress_trades(state.own_trades),
            self.compress_trades(state.market_trades),
            state.position,
            self.compress_observations(state.observations),
        ]

    def compress_listings(
        self, listings: dict[Symbol, Listing]
    ) -> list[list[Any]]:
        compressed = []
        for listing in listings.values():
            compressed.append(
                [listing.symbol, listing.product, listing.denomination]
            )

        return compressed

    def compress_order_depths(
        self, order_depths: dict[Symbol, OrderDepth]
    ) -> dict[Symbol, list[Any]]:
        compressed = {}
        for symbol, order_depth in order_depths.items():
            compressed[symbol] = [
                order_depth.buy_orders,
                order_depth.sell_orders,
            ]

        return compressed

    def compress_trades(
        self, trades: dict[Symbol, list[Trade]]
    ) -> list[list[Any]]:
        compressed = []
        for arr in trades.values():
            for trade in arr:
                compressed.append(
                    [
                        trade.symbol,
                        trade.price,
                        trade.quantity,
                        trade.buyer,
                        trade.seller,
                        trade.timestamp,
                    ]
                )

        return compressed

    def compress_observations(self, observations: Observation) -> list[Any]:
        conversion_observations = {}
        for (
            product,
            observation,
        ) in observations.conversionObservations.items():
            conversion_observations[product] = [
                observation.bidPrice,
                observation.askPrice,
                observation.transportFees,
                observation.exportTariff,
                observation.importTariff,
                observation.sugarPrice,
                observation.sunlightIndex,
            ]

        return [observations.plainValueObservations, conversion_observations]

    def compress_orders(
        self, orders: dict[Symbol, list[Order]]
    ) -> list[list[Any]]:
        compressed = []
        for arr in orders.values():
            for order in arr:
                compressed.append([order.symbol, order.price, order.quantity])

        return compressed

    def to_json(self, value: Any) -> str:
        return json.dumps(value, cls=ProsperityEncoder, separators=(",", ":"))

    def truncate(self, value: str, max_length: int) -> str:
        lo, hi = 0, min(len(value), max_length)
        out = ""

        while lo <= hi:
            mid = (lo + hi) // 2

            candidate = value[:mid]
            if len(candidate) < len(value):
                candidate += "..."

            encoded_candidate = json.dumps(candidate)

            if len(encoded_candidate) <= max_length:
                out = candidate
                lo = mid + 1
            else:
                hi = mid - 1

        return out


logger = Logger()


class UnImplementedException(Exception):
    message = "NOT IMPLEMENTED"


class PricingStrategy:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.limit = limits[symbol]

    @abstractmethod
    def get_price(self, state: TradingState) -> float | None:
        raise NotImplementedError()

    def save(self) -> JSON:
        return None

    def load(self, data: JSON) -> None:
        pass


class Strategy:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.limit = limits[symbol]
        self.orders: list[Order] = []
        strategies[symbol] = self
        self.id = None

    @abstractmethod
    def act(self, state: TradingState) -> None:
        raise NotImplementedError()

    def to_call_next(self) -> bool:
        """
        Used by Ensemble strategies. If True, the ensemble may evaluate the next strategy.
        By default, it returns True if no orders were placed, allowing a fallback strategy to run.
        """
        return len(self.orders) == 0

    def run(self, state: TradingState) -> list[Order]:
        self.orders = []
        self.act(state)
        return self.orders

    def log(self, type_: str, id: str, summary: str, desc: str):
        to_log = {}
        to_log["type"] = type_
        to_log["product"] = self.symbol
        if id is not None and len(id) > 0:
            to_log["id"] = id
        to_log["summary"] = summary or ""
        to_log["desc"] = desc or ""
        logger.print(json.dumps(to_log))

    def log_trade(self, side: str, qty: int, price: int, tag: str) -> None:
        self.log(side, self.id, f"{qty}@{price}", tag)

    def buy(self, price: int, quantity: int, tag: str = "") -> None:
        self.log_trade("BUY", quantity, price, tag)
        self.orders.append(Order(self.symbol, price, quantity))

    def sell(self, price: int, quantity: int, tag: str = "") -> None:
        self.log_trade("SELL", quantity, price, tag)
        self.orders.append(Order(self.symbol, price, -quantity))

    def save(self) -> JSON:
        return None

    def load(self, data: JSON) -> None:
        pass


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
            self.buy(best_ask, 1, f"debug_initial_buy_at_{best_ask}")
            self.has_bought = True

    def save(self) -> JSON:
        return self.has_bought

    def load(self, data: JSON) -> None:
        if isinstance(data, bool):
            self.has_bought = data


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
                        ask_price, qty_to_take, f"taking_ask_at_{ask_price}"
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
                        f"taking_bid_at_{bid_price}",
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

                self.buy(
                    narrow_price,
                    narrow_buy_capacity,
                    f"passive_narrow_buy_{narrow_price}",
                )
                to_buy -= narrow_buy_capacity

            # Quote the remainder at wide bounds
            if to_buy > 0:
                wide_price = buy_threshold
                if best_bid is not None:
                    wide_price = min(buy_threshold, best_bid + 1)

                self.buy(wide_price, to_buy, f"passive_wide_buy_{wide_price}")

        if to_sell > 0:
            # Quote narrow bounds first
            if narrow_sell_capacity > 0:
                narrow_price = narrow_sell_threshold
                if best_ask is not None:
                    narrow_price = max(narrow_sell_threshold, best_ask - 1)

                self.sell(
                    narrow_price,
                    narrow_sell_capacity,
                    f"passive_narrow_sell_{narrow_price}",
                )
                to_sell -= narrow_sell_capacity

            # Quote the remainder at wide bounds
            if to_sell > 0:
                wide_price = sell_threshold
                if best_ask is not None:
                    wide_price = max(sell_threshold, best_ask - 1)

                self.sell(
                    wide_price, to_sell, f"passive_wide_sell_{wide_price}"
                )

    def save(self) -> JSON:
        return self.pricing_strategy.save()

    def load(self, data: JSON) -> None:
        self.pricing_strategy.load(data)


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
    ):
        """
        :param sell_ladder: A list of (offset_from_fv, quantity) pairs.
        :param buy_edge: The required discount from FV to buy/recover inventory.
        :param passive_order_cap: The maximum volume of a single passive penny-pinching order during accumulation.
        """
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.sell_ladder = sell_ladder
        self.buy_edge = buy_edge
        self.passive_order_cap = passive_order_cap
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
                            f"initial_accumulation_take_best_ask_at_{best_ask}",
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
                            p1 = max(p1, best_bid + 1)
                        prices_to_quote.append((p1, chunk1))

                        p2 = best_ask - 2
                        if best_bid is not None:
                            p2 = max(p2, best_bid + 1)
                        prices_to_quote.append((p2, chunk2))
                    elif best_bid is not None:
                        prices_to_quote.append((best_bid + 1, chunk1 + chunk2))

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
                                f"initial_accumulation_passive_at_{p}",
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
                                    f"ladder_sell_hit_bid_at_{bid_price}_(fv={fair_value:.1f})",
                                )
                                qty_to_sell -= trade_qty
                                sell_capacity -= trade_qty

                # Passive Selling (Provide Liquidity)
                if qty_to_sell > 0:
                    # Post at target sell price, but penny the best ask if it's better
                    post_price = math.ceil(target_sell_price)
                    if best_ask is not None:
                        post_price = max(post_price, best_ask - 1)
                        # Make sure we don't cross the spread
                        if best_bid is not None:
                            post_price = max(post_price, best_bid + 1)

                    self.sell(
                        post_price,
                        qty_to_sell,
                        f"ladder_sell_passive_at_{post_price}_(fv={fair_value:.1f})",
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
                                f"opportunistic_buy_hit_ask_at_{ask_price}_(fv={fair_value:.1f})",
                            )
                            to_buy -= trade_qty

            # Passive Buying (Provide Liquidity)
            if to_buy > 0:
                # Post at target buy price, but penny the best bid if it's better
                post_price = math.floor(target_buy_price)
                if best_bid is not None:
                    post_price = min(post_price, best_bid + 1)
                    # Make sure we don't cross the spread
                    if best_ask is not None:
                        post_price = min(post_price, best_ask - 1)

                self.buy(
                    post_price,
                    to_buy,
                    f"opportunistic_buy_passive_at_{post_price}_(fv={fair_value:.1f})",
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


class MidPriceStrategy(PricingStrategy):
    """
    Calculates fair value simply as the average of the best bid and best ask.
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        return (best_bid + best_ask) / 2.0


class MidPriceWorstStrategy(PricingStrategy):
    """
    Calculates fair value simply as the average of the best bid and best ask.
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        best_bid = min(order_depth.buy_orders.keys())
        best_ask = max(order_depth.sell_orders.keys())
        return (best_bid + best_ask) / 2.0


class VolumeWeightedPricingStrategy(PricingStrategy):
    """
    Calculates fair value weighted by the volume at each bid and ask.
    Leans fair value away from the side with more volume (orderbook imbalance).
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        p_sum = 0
        q_sum = 0

        for bid_price, qty in order_depth.buy_orders.items():
            p_sum += qty * bid_price
            q_sum += qty

        for ask_price, qty in order_depth.sell_orders.items():
            qty = -qty
            p_sum += qty * ask_price
            q_sum += qty

        return p_sum / q_sum


class Level2PricingStrategy(PricingStrategy):
    """
    Calculates fair value using the second level of the orderbook (bid_2 and ask_2).
    This is useful for assets where the second level provides a more stable or
    'true' estimation of the underlying value. It remembers the last valid fair
    value for a configurable period if the second level becomes temporarily missing.
    """

    def __init__(self, symbol: str, max_age_ticks: int = 15):
        super().__init__(symbol)
        self.max_age_timestamps = max_age_ticks * 100
        self.last_fv: float | None = None
        self.last_seen_time: int = -1

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if order_depth:
            buy_prices = sorted(order_depth.buy_orders.keys(), reverse=True)
            sell_prices = sorted(order_depth.sell_orders.keys())

            # Check if we have at least 2 levels on both sides
            if len(buy_prices) >= 2 and len(sell_prices) >= 2:
                bid_2 = buy_prices[1]
                ask_2 = sell_prices[1]
                current_fv = (bid_2 + ask_2) / 2.0

                self.last_fv = current_fv
                self.last_seen_time = state.timestamp
                return current_fv

        # If Level 2 is missing, fall back to our cached 'stable' price if it's not too old
        if self.last_fv is not None:
            if (
                state.timestamp - self.last_seen_time
                <= self.max_age_timestamps
            ):
                return self.last_fv

        return None

    def save(self) -> JSON:
        return {"fv": self.last_fv, "time": self.last_seen_time}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            self.last_fv = data.get("fv")
            self.last_seen_time = data.get("time", -1)


class SMAPricingStrategy(PricingStrategy):
    """
    Calculates fair value as the Simple Moving Average (SMA) of an underlying pricing strategy.
    If no child strategy is provided, it defaults to taking the SMA of the mid-price.
    """

    def __init__(
        self,
        symbol: str,
        child: PricingStrategy | None = None,
        window_size: int = 20,
    ):
        super().__init__(symbol)
        self.child = child
        self.window_size = window_size
        self.history = deque(maxlen=window_size)

    def get_price(self, state: TradingState) -> float | None:
        price = None
        if self.child:
            price = self.child.get_price(state)
        else:
            order_depth = state.order_depths.get(self.symbol)
            if (
                order_depth
                and order_depth.buy_orders
                and order_depth.sell_orders
            ):
                best_bid = max(order_depth.buy_orders.keys())
                best_ask = min(order_depth.sell_orders.keys())
                price = (best_bid + best_ask) / 2.0

        if price is not None:
            self.history.append(price)

        if self.history:
            return sum(self.history) / len(self.history)
        return None

    def save(self) -> JSON:
        return {
            "history": list(self.history),
            "child_data": self.child.save() if self.child else None,
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "history" in data and isinstance(data["history"], list):
                self.history = deque(data["history"], maxlen=self.window_size)
            if "child_data" in data and self.child:
                self.child.load(data["child_data"])


class EMAPricingStrategy(PricingStrategy):
    """
    Calculates fair value as the Exponential Moving Average (EMA) of an underlying pricing strategy.
    More responsive to recent price changes than the Simple Moving Average (SMA).
    If no child strategy is provided, it defaults to taking the EMA of the mid-price.
    """

    def __init__(
        self,
        symbol: str,
        child: PricingStrategy | None = None,
        alpha: float = 0.1,
    ):
        super().__init__(symbol)
        self.child = child
        self.alpha = alpha
        self.ema: float | None = None

    def get_price(self, state: TradingState) -> float | None:
        price = None
        if self.child:
            price = self.child.get_price(state)
        else:
            order_depth = state.order_depths.get(self.symbol)
            if (
                order_depth
                and order_depth.buy_orders
                and order_depth.sell_orders
            ):
                best_bid = max(order_depth.buy_orders.keys())
                best_ask = min(order_depth.sell_orders.keys())
                price = (best_bid + best_ask) / 2.0

        if price is not None:
            if self.ema is None:
                self.ema = price
            else:
                self.ema = (self.alpha * price) + ((1 - self.alpha) * self.ema)

        return self.ema

    def save(self) -> JSON:
        return {
            "ema": self.ema,
            "child_data": self.child.save() if self.child else None,
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "ema" in data and isinstance(data["ema"], (float, int)):
                self.ema = float(data["ema"])
            if "child_data" in data and self.child:
                self.child.load(data["child_data"])


class MicropriceStrategy(PricingStrategy):
    """
    Calculates fair value weighted by the volume at the best bid and best ask.
    Leans fair value away from the side with more volume (orderbook imbalance).
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())

        bid_vol = order_depth.buy_orders[best_bid]
        ask_vol = -order_depth.sell_orders[
            best_ask
        ]  # Sell orders have negative volume
        total_vol = bid_vol + ask_vol

        if total_vol > 0:
            return (best_bid * ask_vol + best_ask * bid_vol) / total_vol
        return (best_bid + best_ask) / 2.0


class LinearDriftStrategy(PricingStrategy):
    """
    Calculates fair value assuming a steady linear appreciation (or depreciation) over time.
    Requires a known drift rate per timestamp unit. The strategy estimates the base price (at t=0)
    using an Exponential Moving Average (EMA) of the drift-adjusted observed mid-prices, allowing
    it to adapt to intraday shifts rather than relying solely on the first observation.
    """

    def __init__(
        self,
        symbol: str,
        drift_per_timestamp: float,
        alpha: float = 0.05,
    ):
        super().__init__(symbol)
        self.drift_per_timestamp = drift_per_timestamp
        self.alpha = alpha
        self.base_price_ema: float | None = None

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            if self.base_price_ema is not None:
                return self.base_price_ema + (
                    self.drift_per_timestamp * state.timestamp
                )
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        current_mid = (best_bid + best_ask) / 2.0

        # Calculate the implied base price at t=0 for this observation
        implied_base_price = current_mid - (
            self.drift_per_timestamp * state.timestamp
        )

        if self.base_price_ema is None:
            self.base_price_ema = implied_base_price
        else:
            # Update the EMA of the base price
            self.base_price_ema = (self.alpha * implied_base_price) + (
                (1 - self.alpha) * self.base_price_ema
            )

        return self.base_price_ema + (
            self.drift_per_timestamp * state.timestamp
        )

    def save(self) -> JSON:
        return self.base_price_ema

    def load(self, data: JSON) -> None:
        if isinstance(data, (float, int)):
            self.base_price_ema = float(data)


class MarketMakingStrategy(Strategy):
    """
    A Market Making Strategy that provides liquidity by quoting passive buy and sell orders
    around a dynamically calculated fair value. It also actively takes liquidity if the
    orderbook crosses its adjusted fair value.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        spread_half: float = 1.0,
        inventory_risk_aversion: float = 2.0,
        window_size: int = 10,
    ):
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.spread_half = spread_half
        self.inventory_risk_aversion = inventory_risk_aversion
        self.window_size = window_size
        self.window = deque()

    def act(self, state: TradingState) -> None:
        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            return

        order_depth = state.order_depths.get(self.symbol)

        # Safely handle empty books
        buy_orders = (
            order_depth.buy_orders
            if order_depth and order_depth.buy_orders
            else {}
        )
        sell_orders = (
            order_depth.sell_orders
            if order_depth and order_depth.sell_orders
            else {}
        )

        best_bid = max(buy_orders.keys()) if buy_orders else 0
        best_ask = min(sell_orders.keys()) if sell_orders else int(1e9)

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # Inventory Management: Adjust fair value based on current position.
        # If position > 0 (long), skew fair value downwards to encourage selling and discourage buying.
        # If position < 0 (short), skew fair value upwards to encourage buying and discourage selling.
        inventory_skew = (position / self.limit) * self.inventory_risk_aversion
        adjusted_fair_value = fair_value - inventory_skew

        target_buy_price = round(adjusted_fair_value - self.spread_half)
        target_sell_price = round(adjusted_fair_value + self.spread_half)

        # Track position saturation for liquidation
        self.window.append(abs(position) == self.limit)
        if len(self.window) > self.window_size:
            self.window.popleft()

        soft_liquidate = (
            len(self.window) == self.window_size
            and sum(self.window) >= self.window_size / 2
            and self.window[-1]
        )
        hard_liquidate = len(self.window) == self.window_size and all(
            self.window
        )

        # 1. Active Trading (Taking Liquidity)
        # Check if we can profitably cross the spread based on our adjusted fair value.
        for ask_price, vol in sorted(sell_orders.items()):
            if ask_price < adjusted_fair_value and to_buy > 0:
                qty = min(to_buy, -vol)
                if qty > 0:
                    self.buy(ask_price, qty, "active_buy_undervalued")
                    to_buy -= qty

        if to_buy > 0 and hard_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(int(fair_value), qty, "hard_liquidation_buy")
                to_buy -= qty

        if to_buy > 0 and soft_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(int(fair_value - 2), qty, "soft_liquidation_buy")
                to_buy -= qty

        for bid_price, vol in sorted(buy_orders.items(), reverse=True):
            if bid_price > adjusted_fair_value and to_sell > 0:
                qty = min(to_sell, vol)
                if qty > 0:
                    self.sell(bid_price, qty, "active_sell_overvalued")
                    to_sell -= qty

        if to_sell > 0 and hard_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(int(fair_value), qty, "hard_liquidation_sell")
                to_sell -= qty

        if to_sell > 0 and soft_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(int(fair_value + 2), qty, "soft_liquidation_sell")
                to_sell -= qty

        # 2. Passive Market Making (Providing Liquidity)
        # Place remaining limit orders around the adjusted fair value.
        if to_buy > 0:
            # Ensure we don't accidentally cross the spread passively with our quotes
            buy_price = int(min(target_buy_price, best_ask - 1))
            self.buy(buy_price, to_buy, "passive_market_making_buy")

        if to_sell > 0:
            # Ensure we don't accidentally cross the spread passively with our quotes
            sell_price = int(max(target_sell_price, best_bid + 1))
            self.sell(sell_price, to_sell, "passive_market_making_sell")

    def save(self) -> JSON:
        return {
            "pricing_data": self.pricing_strategy.save(),
            "window": list(self.window),
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "pricing_data" in data:
                self.pricing_strategy.load(data["pricing_data"])
            if "window" in data and isinstance(data["window"], list):
                self.window = deque(data["window"])


class ActiveTrendingStrategy(MarketMakingStrategy):
    """
    A specialized Market Making strategy designed for stable growth/trending assets.
    It calculates fair value using the provided PricingStrategy (e.g., LinearDriftStrategy).
    However, because the asset is trending, posting passive orders risks severe adverse selection
    (getting run over by the trend).

    Therefore, this strategy ONLY takes active liquidity if the market price deviates
    significantly from the projected fair value (requiring a minimum edge).
    It places NO passive resting orders.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        edge_required: float = 2.0,
        inventory_risk_aversion: float = 2.0,
        window_size: int = 10,
    ):
        # We inherit from MarketMakingStrategy to reuse the state/liquidation mechanics
        # but set spread_half to 0 since we won't use it.
        super().__init__(
            symbol,
            pricing_strategy,
            spread_half=0.0,
            inventory_risk_aversion=inventory_risk_aversion,
            window_size=window_size,
        )
        self.edge_required = edge_required

    def act(self, state: TradingState) -> None:
        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            return

        order_depth = state.order_depths.get(self.symbol)

        # Safely handle empty books
        buy_orders = (
            order_depth.buy_orders
            if order_depth and order_depth.buy_orders
            else {}
        )
        sell_orders = (
            order_depth.sell_orders
            if order_depth and order_depth.sell_orders
            else {}
        )

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # Inventory Management: Skew the fair value based on current position
        inventory_skew = (position / self.limit) * self.inventory_risk_aversion
        adjusted_fair_value = fair_value - inventory_skew

        # Track position saturation for liquidation
        self.window.append(abs(position) == self.limit)
        if len(self.window) > self.window_size:
            self.window.popleft()

        soft_liquidate = (
            len(self.window) == self.window_size
            and sum(self.window) >= self.window_size / 2
            and self.window[-1]
        )
        hard_liquidate = len(self.window) == self.window_size and all(
            self.window
        )

        # 1. Active Trading (Taking Liquidity ONLY)
        for ask_price, vol in sorted(sell_orders.items()):
            # Only buy if the ask is cheaper than adjusted fair value minus our required edge
            if (
                ask_price <= adjusted_fair_value - self.edge_required
                and to_buy > 0
            ):
                qty = min(to_buy, -vol)
                if qty > 0:
                    self.buy(
                        ask_price,
                        qty,
                        f"active_trend_buy (edge={adjusted_fair_value - ask_price:.2f})",
                    )
                    to_buy -= qty

        if to_buy > 0 and hard_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(int(fair_value), qty, "hard_liquidation_buy")
                to_buy -= qty

        if to_buy > 0 and soft_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(int(fair_value - 2), qty, "soft_liquidation_buy")
                to_buy -= qty

        for bid_price, vol in sorted(buy_orders.items(), reverse=True):
            # Only sell if the bid is higher than adjusted fair value plus our required edge
            if (
                bid_price >= adjusted_fair_value + self.edge_required
                and to_sell > 0
            ):
                qty = min(to_sell, vol)
                if qty > 0:
                    self.sell(
                        bid_price,
                        qty,
                        f"active_trend_sell (edge={bid_price - adjusted_fair_value:.2f})",
                    )
                    to_sell -= qty

        if to_sell > 0 and hard_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(int(fair_value), qty, "hard_liquidation_sell")
                to_sell -= qty

        if to_sell > 0 and soft_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(int(fair_value + 2), qty, "soft_liquidation_sell")
                to_sell -= qty


class OBISkewedMarketMakingStrategy(Strategy):
    """
    A specialized Market Making strategy that uses Order Book Imbalance (OBI)
    and a rolling Z-Score to skew quotes, while strictly managing inventory.
    Designed for mean-reverting, range-bound assets with wide spreads.
    """

    def __init__(
        self,
        symbol: str,
        window_size: int = 50,
        z_threshold: float = 1.0,
        obi_buy_threshold: float = 0.7,
        obi_sell_threshold: float = 0.3,
        inventory_extreme: float = 0.7,
    ):
        super().__init__(symbol)
        self.window_size = window_size
        self.z_threshold = z_threshold
        self.obi_buy_threshold = obi_buy_threshold
        self.obi_sell_threshold = obi_sell_threshold
        self.inventory_extreme = inventory_extreme
        self.history = deque(maxlen=window_size)

    def act(self, state: TradingState) -> None:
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

        self.history.append(mid_price)

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        if len(self.history) < self.window_size // 2:
            # Fallback to simple passive quoting if not enough data is accumulated yet
            if to_buy > 0:
                self.buy(best_bid, to_buy, "initial_mm_buy")
            if to_sell > 0:
                self.sell(best_ask, to_sell, "initial_mm_sell")
            return

        # 1. Calculate Z-Score
        mean = sum(self.history) / len(self.history)
        variance = sum((p - mean) ** 2 for p in self.history) / len(
            self.history
        )
        std_dev = max(math.sqrt(variance), 1.0)  # Prevent division by zero
        z_score = (mid_price - mean) / std_dev

        # 2. Calculate Order Book Imbalance (OBI)
        total_bid_vol = sum(order_depth.buy_orders.values())
        total_ask_vol = sum(
            abs(vol) for vol in order_depth.sell_orders.values()
        )
        total_vol = total_bid_vol + total_ask_vol
        obi = total_bid_vol / total_vol if total_vol > 0 else 0.5

        # Determine Baseline Quotes (Centered around the Mean)
        # Quoting around the mean ensures taker bots actually hit our orders.
        spread_half = 2.0
        target_bid = math.floor(mean - spread_half)
        target_ask = math.ceil(mean + spread_half)

        # 3. Evaluate Signals (Alpha)
        is_bullish = (
            z_score < -self.z_threshold and obi > self.obi_buy_threshold
        )
        is_bearish = (
            z_score > self.z_threshold and obi < self.obi_sell_threshold
        )

        if is_bullish:
            # Quote aggressively on the Bid (step up towards mean), widen the Ask to avoid selling
            target_bid = math.floor(mean - spread_half + 1)
            target_ask = math.ceil(mean + spread_half + 2)
        elif is_bearish:
            # Quote aggressively on the Ask (step down towards mean), pull the Bid back
            target_ask = math.ceil(mean + spread_half - 1)
            target_bid = math.floor(mean - spread_half - 2)

        # 4. Inventory Management (Risk Control - Overrides Signals)
        inv_ratio = position / self.limit

        # Apply a continuous inventory skew to the target prices
        inventory_skew = inv_ratio * 2.0
        target_bid -= inventory_skew
        target_ask -= inventory_skew

        target_bid = round(target_bid)
        target_ask = round(target_ask)

        if inv_ratio > self.inventory_extreme:
            # Holding too much long inventory -> Flatten near fair value
            target_bid = None
            target_ask = math.floor(mean - 1)
        elif inv_ratio < -self.inventory_extreme:
            # Holding too much short inventory -> Flatten near fair value
            target_ask = None
            target_bid = math.ceil(mean + 1)

        # Prevent passively crossing the actual order book
        if target_bid is not None and target_bid >= best_ask:
            target_bid = best_ask - 1
        if target_ask is not None and target_ask <= best_bid:
            target_ask = best_bid + 1

        # Prevent our own quotes from crossing each other
        if (
            target_bid is not None
            and target_ask is not None
            and target_bid >= target_ask
        ):
            target_bid = target_ask - 1

        # 5. Place Quotes
        if to_buy > 0 and target_bid is not None:
            self.buy(
                target_bid,
                to_buy,
                f"obi_skew_buy (z={z_score:.1f}, obi={obi:.2f}, inv={inv_ratio:.2f})",
            )

        if to_sell > 0 and target_ask is not None:
            self.sell(
                target_ask,
                to_sell,
                f"obi_skew_sell (z={z_score:.1f}, obi={obi:.2f}, inv={inv_ratio:.2f})",
            )

    def save(self) -> JSON:
        return list(self.history)

    def load(self, data: JSON) -> None:
        if isinstance(data, list):
            self.history = deque(data, maxlen=self.window_size)


class MeanReversionStrategy(Strategy):
    """
    A Mean Reversion Strategy that uses a moving average to estimate fair value.
    It buys when the price significantly drops below the moving average and sells
    when it rises significantly above it.
    """

    def __init__(
        self,
        symbol: str,
        window_size: int = 20,
        threshold_std_dev: float = 2.0,
    ):
        super().__init__(symbol)
        self.window_size = window_size
        self.threshold_std_dev = threshold_std_dev
        self.history = deque(maxlen=window_size)

    def act(self, state: TradingState) -> None:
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

        self.history.append(mid_price)

        if len(self.history) < 2:
            return  # Not enough data for std dev calculation

        # Calculate moving average and standard deviation
        sma = sum(self.history) / len(self.history)
        variance = sum((p - sma) ** 2 for p in self.history) / len(
            self.history
        )
        std_dev = math.sqrt(variance)

        # Use a minimum std dev to avoid division by zero or tiny thresholds on static prices
        std_dev = max(std_dev, 1.0)

        threshold = self.threshold_std_dev * std_dev

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # If current price is significantly below the SMA, we buy (expecting mean reversion upwards)
        if mid_price < sma - threshold and to_buy > 0:
            for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                if ask_price <= sma:  # Buy up to the mean
                    qty = min(to_buy, -ask_vol)
                    if qty > 0:
                        self.buy(ask_price, qty, "mean_reversion_buy")
                        to_buy -= qty

        # If current price is significantly above the SMA, we sell (expecting mean reversion downwards)
        elif mid_price > sma + threshold and to_sell > 0:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                if bid_price >= sma:  # Sell down to the mean
                    qty = min(to_sell, bid_vol)
                    if qty > 0:
                        self.sell(bid_price, qty, "mean_reversion_sell")
                        to_sell -= qty

    def save(self) -> JSON:
        return list(self.history)

    def load(self, data: JSON) -> None:
        if isinstance(data, list):
            self.history = deque(data, maxlen=self.window_size)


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
                            ask_price, qty, f"imbalance_buy ({imbalance:.2f})"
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
                            bid_price, qty, f"imbalance_sell ({imbalance:.2f})"
                        )
                        to_sell -= qty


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
                        self.buy(ask_price, qty, "vwap_reversion_buy")
                        to_buy -= qty

        # If mid_price is well above VWAP -> overvalued -> sell
        elif mid_price > vwap + self.threshold and to_sell > 0:
            for bid_price, bid_vol in sorted(
                order_depth.buy_orders.items(), reverse=True
            ):
                if bid_price >= vwap:  # Don't sell below VWAP
                    qty = min(to_sell, bid_vol)
                    if qty > 0:
                        self.sell(bid_price, qty, "vwap_reversion_sell")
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


class ZScoreStrategy(Strategy):
    """
    A Statistical Arbitrage Strategy based on the Z-Score of the price.
    Calculates a rolling mean and standard deviation.
    Buys when the Z-Score is extremely negative (undervalued).
    Sells when the Z-Score is extremely positive (overvalued).
    Optionally closes positions when the Z-Score reverts near zero.

    *Safeguarded*: Only takes liquidity at the best bid/ask to prevent
    accidentally sweeping the orderbook and ruining the average execution price
    on highly volatile assets.
    """

    def __init__(
        self,
        symbol: str,
        window_size: int = 50,
        entry_z: float = 2.0,
        exit_z: float = 0.5,
    ):
        super().__init__(symbol)
        self.window_size = window_size
        self.entry_z = entry_z
        self.exit_z = exit_z
        self.history = deque(maxlen=window_size)

    def act(self, state: TradingState) -> None:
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

        self.history.append(mid_price)

        if len(self.history) < self.window_size // 2:
            return

        mean = sum(self.history) / len(self.history)
        variance = sum((p - mean) ** 2 for p in self.history) / len(
            self.history
        )
        std_dev = math.sqrt(variance)

        if std_dev == 0:
            std_dev = 1.0

        z_score = (mid_price - mean) / std_dev

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # Entry logic: Exceptionally low
        if z_score < -self.entry_z and to_buy > 0:
            # SAFEGUARD: Only take the best available ask. Do not sweep the book.
            # Sweeping the book on a volatile asset ruins the entry price.
            best_ask_vol = -order_depth.sell_orders[best_ask]
            qty = min(to_buy, best_ask_vol)
            if best_ask <= mean - 2:
                self.buy(
                    best_ask, qty, f"z_score_entry_long (z={z_score:.2f})"
                )

        # Entry logic: Exceptionally high
        elif z_score > self.entry_z and to_sell > 0:
            # SAFEGUARD: Only take the best available bid.
            best_bid_vol = order_depth.buy_orders[best_bid]
            qty = min(to_sell, best_bid_vol)
            if best_bid >= mean + 2:
                self.sell(
                    best_bid, qty, f"z_score_entry_short (z={z_score:.2f})"
                )

        # Exit logic: Reverting from low (Close Long)
        elif position > 0 and z_score > -self.exit_z:
            best_bid_vol = order_depth.buy_orders[best_bid]
            qty_to_close = min(position, best_bid_vol)
            # Ensure we are actually exiting in profit or safely near the mean
            if qty_to_close > 0 and best_bid >= mean - 2:
                self.sell(
                    best_bid,
                    qty_to_close,
                    f"z_score_exit_long (z={z_score:.2f})",
                )

        # Exit logic: Reverting from high (Close Short)
        elif position < 0 and z_score < self.exit_z:
            best_ask_vol = -order_depth.sell_orders[best_ask]
            qty_to_close = min(-position, best_ask_vol)
            if qty_to_close > 0 and best_ask <= mean + 2:
                self.buy(
                    best_ask,
                    qty_to_close,
                    f"z_score_exit_short (z={z_score:.2f})",
                )

    def save(self) -> JSON:
        return list(self.history)

    def load(self, data: JSON) -> None:
        if isinstance(data, list):
            self.history = deque(data, maxlen=self.window_size)


class LiquidityProbeStrategy(Strategy):
    """
    A debug strategy designed to probe the orderbook liquidity and test fill rates.
    It constantly places a single-unit limit order at a configurable offset from the
    current best bid or best ask.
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
                    self.buy(price, 1, f"probe_buy_at_best_bid+{self.offset}")
                else:
                    # Fallback if book is empty
                    best_ask = (
                        min(order_depth.sell_orders.keys())
                        if order_depth.sell_orders
                        else 10000
                    )
                    self.buy(best_ask - 1, 1, "probe_buy_empty_book")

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
                    self.sell(
                        price, 1, f"probe_sell_at_best_ask-{self.offset}"
                    )
                else:
                    # Fallback if book is empty
                    best_bid = (
                        max(order_depth.buy_orders.keys())
                        if order_depth.buy_orders
                        else 0
                    )
                    self.sell(best_bid + 1, 1, "probe_sell_empty_book")


class FallbackEnsembleStrategy(Strategy):
    """
    Executes the first strategy in the list that produces orders.
    Useful for prioritizing high-conviction, specialized strategies (like Arbitrage or News Trading)
    over low-conviction fallback strategies (like passive Market Making).
    """

    def __init__(self, symbol: str, strategies: list[Strategy]):
        super().__init__(symbol)
        self.strategies = strategies

    def act(self, state: TradingState) -> None:
        pass

    def run(self, state: TradingState) -> list[Order]:
        self.orders = []

        for strat in self.strategies:
            strat_orders = strat.run(state)
            if strat_orders:
                self.orders = strat_orders
                break  # Stop checking once we find a strategy that wants to trade

        return self.orders

    def save(self) -> JSON:
        return [strat.save() for strat in self.strategies]

    def load(self, data: JSON) -> None:
        if isinstance(data, list) and len(data) == len(self.strategies):
            for strat, state_data in zip(self.strategies, data):
                strat.load(state_data)


ACO = "ASH_COATED_OSMIUM"
IPR = "INTARIAN_PEPPER_ROOT"


class BlendedAnchorPricingStrategy(PricingStrategy):
    """
    Blends a hard anchor price (e.g. the structural mean of a stationary asset)
    with an adaptive child pricing strategy. The anchor weight pulls the fair
    value towards the long-run mean, while the child weight lets it follow
    short-term flow.
    """

    def __init__(
        self,
        symbol: str,
        anchor_price: float,
        child: PricingStrategy,
        anchor_weight: float = 0.7,
    ):
        super().__init__(symbol)
        self.anchor_price = float(anchor_price)
        self.child = child
        self.anchor_weight = float(anchor_weight)

    def get_price(self, state: TradingState) -> float | None:
        child_price = self.child.get_price(state)
        if child_price is None:
            return self.anchor_price
        w = self.anchor_weight
        return w * self.anchor_price + (1.0 - w) * child_price

    def save(self) -> JSON:
        return {"child_data": self.child.save()}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict) and "child_data" in data:
            self.child.load(data["child_data"])


class TwoChildBlendPricingStrategy(PricingStrategy):
    """
    Linear combination of two child pricing strategies:
        price = weight_a * a.get_price() + (1 - weight_a) * b.get_price()
    If either child returns None, falls back to the other; if both are None,
    returns None.
    """

    def __init__(
        self,
        symbol: str,
        a: PricingStrategy,
        b: PricingStrategy,
        weight_a: float = 0.5,
    ):
        super().__init__(symbol)
        self.a = a
        self.b = b
        self.weight_a = float(weight_a)

    def get_price(self, state: TradingState) -> float | None:
        pa = self.a.get_price(state)
        pb = self.b.get_price(state)
        if pa is None and pb is None:
            return None
        if pa is None:
            return pb
        if pb is None:
            return pa
        return self.weight_a * pa + (1.0 - self.weight_a) * pb

    def save(self) -> JSON:
        return {"a": self.a.save(), "b": self.b.save()}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "a" in data:
                self.a.load(data["a"])
            if "b" in data:
                self.b.load(data["b"])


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

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            return

        position = state.position.get(self.symbol, 0)
        fair_value -= self.skew_per_unit * position

        obi = _full_book_obi(order_depth)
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
                    self.buy(ask_price, qty, f"smart_take_ask_{ask_price}")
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
                    self.sell(bid_price, qty, f"smart_take_bid_{bid_price}")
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
                if best_bid is not None:
                    price = min(narrow_buy_threshold, best_bid + 1)
                self.buy(
                    price, narrow_buy_capacity, f"smart_q_narrow_buy_{price}"
                )
                to_buy -= narrow_buy_capacity
            if to_buy > 0:
                price = math.floor(fair_value - self.buy_offset)
                if best_bid is not None:
                    price = min(price, best_bid + 1)
                self.buy(price, to_buy, f"smart_q_wide_buy_{price}")

        if to_sell > 0:
            if narrow_sell_capacity > 0:
                price = narrow_sell_threshold
                if best_ask is not None:
                    price = max(narrow_sell_threshold, best_ask - 1)
                self.sell(
                    price, narrow_sell_capacity, f"smart_q_narrow_sell_{price}"
                )
                to_sell -= narrow_sell_capacity
            if to_sell > 0:
                price = math.ceil(fair_value + self.sell_offset)
                if best_ask is not None:
                    price = max(price, best_ask - 1)
                self.sell(price, to_sell, f"smart_q_wide_sell_{price}")

    def save(self) -> JSON:
        return self.pricing_strategy.save()

    def load(self, data: JSON) -> None:
        self.pricing_strategy.load(data)


class FullBookOBIPricingStrategy(PricingStrategy):
    """
    Forecasts a few ticks of forward mid change from the full L1+L2+L3 order
    book imbalance. Returns ``mid + alpha * forecast``.

    Empirical conditional expectation E[d_mid_5 | full_book_OBI bucket] for
    ASH_COATED_OSMIUM (n ~ 30k):

        OBI in (-1.0, -0.5]  -> -3.2  (extreme sell pressure -> momentum DOWN)
        OBI in (-0.5, -0.2]  -> +0.5  (modest)
        OBI in (-0.2, -0.05] -> +1.3  (modest sell flow tends to MEAN REVERT up)
        OBI in (-0.05, 0.05] ->  0.0
        OBI in (+0.05, +0.2] -> -1.3  (modest buy flow MEAN REVERTS down)
        OBI in (+0.2, +0.5]  -> -0.2
        OBI in (+0.5, +1.0]  -> +3.4  (extreme buy pressure -> momentum UP)

    Net: noise OBI is contrarian, extreme OBI is momentum -- a classic
    informed-vs-uninformed flow split. Fair value = mid + alpha * forecast.
    """

    _BUCKETS = (
        (-0.50, -3.2),
        (-0.20, +0.5),
        (-0.05, +1.3),
        (+0.05, +0.0),
        (+0.20, -1.3),
        (+0.50, -0.2),
        (+1.01, +3.4),
    )

    def __init__(self, symbol: str, alpha: float = 1.0):
        super().__init__(symbol)
        self.alpha = float(alpha)

    @classmethod
    def _forecast(cls, obi: float) -> float:
        for upper, fwd in cls._BUCKETS:
            if obi <= upper:
                return fwd
        return 0.0

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid = (best_bid + best_ask) / 2.0

        bid_total = sum(abs(v) for v in order_depth.buy_orders.values())
        ask_total = sum(abs(v) for v in order_depth.sell_orders.values())
        if bid_total + ask_total == 0:
            return mid

        obi = (bid_total - ask_total) / (bid_total + ask_total)
        return mid + self.alpha * self._forecast(obi)


true = True
false = False


class Trader:
    """
    Pattern findings on round 2 datasets (day -1, 0, 1):
      * ASH_COATED_OSMIUM: stationary, mean ~10000, intraday std ~5,
        AR(1) half-life ~2-3 ticks, quoted spread ~16. Aggressive
        mean-reversion plus tight market making is dominant.
      * INTARIAN_PEPPER_ROOT: deterministic linear drift of +1000 per day,
        i.e. dFV/dt = 1e-3 per timestamp, residual std ~2.5 around the line,
        quoted spread ~14. LinearDrift fair value plus bounds-style MM is
        dominant.

    Cross-asset return correlation ~0, so each book is traded independently.
    Both products share a position limit of 80.
    """

    def __init__(self) -> None:

        limits[ACO] = 80
        limits[IPR] = 80

        # Pricing stack for ACO:
        #   1. Anchor at 10000 (the empirical structural mean).
        #   2. Full-book OBI forecast (uses L1+L2+L3 imbalance with a
        #      piecewise lookup that is contrarian for moderate imbalance and
        #      momentum for extreme imbalance -- empirically derived on round
        #      2 data, corr +0.41 with next-tick mid change).
        #   3. EMA-smoothed microprice as a slower flow follower.
        # Blend: 0.65 * anchor + 0.35 * (0.5 * OBI_forecast + 0.5 * EMA_micro)
        # Fair-value stack for ACO (the winning recipe from earlier sweeps):
        # 0.7 * 10000 + 0.3 * EMA(0.015) over Microprice. This pulls quotes
        # firmly back to the structural mean while still tilting with
        # short-term flow.
        aco_ema_micro = EMAPricingStrategy(
            ACO, alpha=0.015, child=MicropriceStrategy(ACO)
        )
        aco_price_strat = BlendedAnchorPricingStrategy(
            ACO,
            anchor_price=10000.0,
            child=aco_ema_micro,
            anchor_weight=0.7,
        )

        # SmartBoundsStrategy adds two empirically-validated improvements
        # over BasicBoundsStrategy:
        #   1) inventory skew: FV_eff = FV - skew_per_unit * position. Pulls
        #      our quotes downward when we are long (encouraging a sell-down)
        #      and upward when short. Recycles inventory faster, which is
        #      essential on a stationary asset where directional risk earns
        #      nothing.
        #   2) OBI take override: in the |OBI| > 0.6 regime (empirical
        #      momentum regime, +/-3.4 ticks of follow-through), we widen the
        #      take threshold by `obi_take_bonus` on the favored side and
        #      shrink it on the unfavored side, lifting more asks (or hitting
        #      more bids) before the impending move and avoiding being picked
        #      off from the wrong side.
        # Parameters tuned by sweep on round 2 days {-1, 0, 1}.
        SmartBoundsStrategy(
            ACO,
            aco_price_strat,
            buy_offset=2,
            sell_offset=2,
            narrow_buy_offset=1,
            narrow_sell_offset=1,
            narrow_qty=20,
            skew_per_unit=0.02,
            obi_take_bonus=2.0,
            obi_strong_threshold=0.6,
        )

        # IPR has a strong deterministic drift of ~+1000 per day. The right
        # alpha is to ride it: accumulate a near-max long, then sell ~1000+
        # above the max buy price. BuyAndHoldStrategy implements exactly this.
        # We feed it LinearDriftStrategy so the small MM-on-the-side leg uses
        # the most accurate possible fair value (drift residual std is only
        # ~2.5 ticks vs the ~14-tick quoted spread).
        # ipr_price_strat = MidPriceStrategy(IPR)
        # ipr_price_strat = MidPriceWorstStrategy(IPR)
        # ipr_price_strat = LinearDriftStrategy(IPR, 1000 / 1_000_000)
        # ipr_price_strat = SMAPricingStrategy(IPR, window_size=20)
        ipr_price_strat = Level2PricingStrategy(IPR, max_age_ticks=10)
        # ipr_price_strat = EMAPricingStrategy(IPR, alpha=0.05)
        # ipr_price_strat = MicropriceStrategy(IPR)
        # ipr_price_strat = VolumeWeightedPricingStrategy(IPR)

        if true:
            BuyAndHoldStrategy(
                IPR,
                pricing_strategy=ipr_price_strat,
                buy_edge=1.0,
                sell_ladder=[
                    # (3.0, 3),
                    # (4.0, 4),
                    (5.0, 5),
                    (8.0, 5),
                    (10.0, 10),
                    (25.0, 15),
                ],
                passive_order_cap=20,
                # sell_offset=1005,
                # trade_qty=3,
                # edge_required=1.0,
            )

        self.strategies = strategies

    def run(
        self, state: TradingState
    ) -> tuple[dict[Symbol, list[Order]], int, str]:
        conversions = 0

        old_data = json.loads(state.traderData) if state.traderData else {}
        new_data = {}

        orders = {}
        for symbol, strategy in self.strategies.items():
            if symbol in old_data:
                # logger.print(f"Loaded start for {symbol}")
                strategy.load(old_data[symbol])
            if symbol in state.order_depths:
                orders[symbol] = strategy.run(state)
            new_data[symbol] = strategy.save()

        trader_data = json.dumps(new_data, separators=(",", ":"))
        # logger.print(f"{orders=}")
        # logger.print(f"{trader_data=}")
        logger.flush(state, orders, conversions, trader_data)
        return orders, conversions, trader_data
