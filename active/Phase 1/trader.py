# import numpy as np
import json
import math
import statistics
from abc import abstractmethod
from collections import deque
from datamodel import (
    Listing,
    Observation,
    Order,
    OrderDepth,
    ProsperityEncoder,
    Symbol,
    Trade,
    TradingState,
)
from math import sqrt
from typing import Any, TypeAlias

JSON: TypeAlias = (
    dict[str, "JSON"] | list["JSON"] | str | int | float | bool | None
)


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


class Strategy:
    def __init__(self, symbol: str, limit: int) -> None:
        self.symbol = symbol
        self.limit = limit
        self.orders: list[Order] = []

    @abstractmethod
    def act(self, state: TradingState) -> None:
        raise NotImplementedError()

    def run(self, state: TradingState) -> list[Order]:
        self.orders = []
        self.act(state)
        return self.orders

    def buy(self, price: int, quantity: int, tag: str = "") -> None:
        if tag:
            logger.print(
                f"BUY: {self.symbol} at {price} qty {quantity} - REASON: {tag}"
            )
        self.orders.append(Order(self.symbol, price, quantity))

    def sell(self, price: int, quantity: int, tag: str = "") -> None:
        if tag:
            logger.print(
                f"SELL: {self.symbol} at {price} qty {quantity} - REASON: {tag}"
            )
        self.orders.append(Order(self.symbol, price, -quantity))

    def save(self) -> JSON:
        return None

    def load(self, data: JSON) -> None:
        pass


class MarketMakingStrategy(Strategy):
    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        self.window = deque()
        self.window_size = 10

    @abstractmethod
    def get_true_value(self, state: TradingState) -> int:
        raise NotImplementedError()

    def act(self, state: TradingState) -> None:
        true_value = self.get_true_value(state)

        order_depth = state.order_depths[self.symbol]
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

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

        max_buy_price = (
            true_value - 1 if position > self.limit * 0.5 else true_value
        )
        min_sell_price = (
            true_value + 1 if position < self.limit * -0.5 else true_value
        )

        for price, volume in sell_orders:
            if to_buy > 0 and price <= max_buy_price:
                quantity = min(to_buy, -volume)
                self.buy(price, quantity)
                to_buy -= quantity

        if to_buy > 0 and hard_liquidate:
            self.buy(true_value, to_buy // 2, "hard_liquidation")
            to_buy -= to_buy // 2

        if to_buy > 0 and soft_liquidate:
            self.buy(true_value - 2, to_buy // 2, "soft_liquidation")
            to_buy -= to_buy // 2

        if to_buy > 0 and buy_orders:
            popular_buy_price = max(buy_orders, key=lambda tup: tup[1])[0]
            self.buy(
                min(max_buy_price, popular_buy_price + 1),
                to_buy,
                "market_making",
            )

        for price, volume in buy_orders:
            if to_sell > 0 and price >= min_sell_price:
                quantity = min(to_sell, volume)
                self.sell(price, quantity, "market_taking")
                to_sell -= quantity

        if to_sell > 0 and hard_liquidate:
            self.sell(true_value, to_sell // 2, "hard_liquidation")
            to_sell -= to_sell // 2

        if to_sell > 0 and soft_liquidate:
            self.sell(true_value + 2, to_sell // 2, "soft_liquidation")
            to_sell -= to_sell // 2

        if to_sell > 0 and sell_orders:
            popular_sell_price = min(sell_orders, key=lambda tup: tup[1])[0]
            self.sell(
                max(min_sell_price, popular_sell_price - 1),
                to_sell,
                "market_making",
            )

    def save(self) -> JSON:
        return list(self.window)

    def load(self, data: JSON) -> None:
        self.window = deque(data)


class HybridResinStrategy(Strategy):
    def __init__(self, product, limit):
        self.product = product
        self.position_limit = limit
        self.soft_position_limit = (
            0.7  # fraction of limit before soft liquidation
        )
        self.price_alt = 1  # quote distance from fair value
        self.window_size = 10
        self.window = deque()
        super().__init__(product, limit)

    def act(self, state):
        # self.orders = []
        if self.product in state.position:
            logger.print(f"{self.product=} | {state.position[self.product]=}")
        position = state.position.get(self.product, 0)
        order_depth = state.order_depths.get(self.product, None)
        if not order_depth:
            return self.orders

        to_buy = self.position_limit - position
        to_sell = self.position_limit + position

        # === Step 1: Look for special opportunities ===

        # Sell if someone is buying at 10008
        if 10008 in order_depth.sell_orders and to_sell > 0:
            vol = -order_depth.sell_orders[10008]
            qty = min(vol, to_sell)
            if qty > 0:
                self.sell(10008, qty, "opportunity_sell")
                to_sell -= qty

        # Buy if someone is selling at 9992
        if 9992 in order_depth.buy_orders and to_buy > 0:
            vol = order_depth.buy_orders[9992]
            qty = min(vol, to_buy)
            if qty > 0:
                self.buy(9992, qty, "opportunity_buy")
                to_buy -= qty

        # === Step 2: Passive market making around fair value ===
        fair_value = 10000
        buy_orders = sorted(order_depth.buy_orders.items(), reverse=True)
        sell_orders = sorted(order_depth.sell_orders.items())

        # Update position saturation tracking
        self.window.append(abs(position) == self.position_limit)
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

        logger.print(f"{hard_liquidate=}")

        # Adjust passive quote prices based on inventory pressure
        max_buy_price = (
            fair_value - self.price_alt
            if position > self.soft_position_limit * self.position_limit
            else fair_value
        )

        min_sell_price = (
            fair_value + self.price_alt
            if position < -self.soft_position_limit * self.position_limit
            else fair_value
        )

        # Place passive buy quotes
        for price, volume in sell_orders:
            if to_buy > 0 and price <= max_buy_price:
                qty = min(to_buy, -volume)
                self.buy(price, qty)
                to_buy -= qty

        if to_buy > 0 and hard_liquidate:
            self.buy(fair_value, to_buy // 2, "hard_liquidation")
            to_buy -= to_buy // 2

        if to_buy > 0 and soft_liquidate:
            self.buy(
                fair_value - self.price_alt, to_buy // 2, "soft_liquidation"
            )
            to_buy -= to_buy // 2

        if to_buy > 0 and buy_orders:
            best_bid_price = max(order_depth.buy_orders.keys())
            price = min(max_buy_price, best_bid_price + 1)
            self.buy(price, to_buy, "market_making")

        # Place passive sell quotes
        for price, volume in buy_orders:
            if to_sell > 0 and price >= min_sell_price:
                qty = min(to_sell, volume)
                self.sell(price, qty, "market_taking")
                to_sell -= qty

        if to_sell > 0 and hard_liquidate:
            self.sell(fair_value, to_sell // 2, "hard_liquidation")
            to_sell -= to_sell // 2

        if to_sell > 0 and soft_liquidate:
            self.sell(
                fair_value + self.price_alt, to_sell // 2, "soft_liquidation"
            )
            to_sell -= to_sell // 2

        if to_sell > 0 and sell_orders:
            best_ask_price = min(order_depth.sell_orders.keys())
            price = max(min_sell_price, best_ask_price - 1)
            self.sell(price, to_sell, "market_making")

    def save(self):
        return list(self.window)

    def load(self, data, *args):
        self.window = deque(data)


class KelpStrategy(MarketMakingStrategy):
    def get_true_value(self, state: TradingState) -> int:
        order_depth = state.order_depths[self.symbol]
        buys = sorted(order_depth.buy_orders.items(), reverse=True)[:3]
        sells = sorted(order_depth.sell_orders.items())[:3]

        buy_vwap = (
            sum(p * v for p, v in buys) / sum(v for _, v in buys)
            if buys
            else 0
        )
        sell_vwap = (
            sum(p * -v for p, v in sells) / sum(-v for _, v in sells)
            if sells
            else 0
        )

        return (
            round((buy_vwap + sell_vwap) / 2)
            if buy_vwap and sell_vwap
            else 10000
        )


class SquidInkStrategy(Strategy):

    def __init__(self, symbol: Symbol, limit: int) -> None:
        super().__init__(symbol, limit)
        # Tunable parameters for mean reversion
        self.MA_WINDOW = 50
        self.ENTRY_THRESHOLD_STD_DEV = 2.0
        self.TRADE_SIZE = 1
        self.TARGET_INVENTORY_LEVEL = 50
        self.NEUTRALIZE_RATE = 1
        self.NEUTRALIZE_WIDTH = 0

        self.price_history = deque(maxlen=self.MA_WINDOW)

    def get_true_value(self, state: TradingState) -> int:
        order_depth = state.order_depths[self.symbol]
        buy_orders = order_depth.buy_orders
        sell_orders = order_depth.sell_orders

        # Calculate mid price from the best bid and best ask
        best_bid = max(buy_orders.keys()) if buy_orders else None
        best_ask = min(sell_orders.keys()) if sell_orders else None
        if best_bid is not None and best_ask is not None:
            return (best_bid + best_ask) // 2
        return 10000  # Default value if no bids/asks available

    def act(self, state: TradingState) -> None:
        order_depth = state.order_depths[self.symbol]
        current_position = state.position.get(self.symbol, 0)

        # Gather the mid price and update the price history
        if order_depth.buy_orders and order_depth.sell_orders:
            best_bid = max(order_depth.buy_orders.keys())
            best_ask = min(order_depth.sell_orders.keys())
            current_mid_price = (best_bid + best_ask) / 2.0
            self.price_history.append(current_mid_price)

        # Compute moving average and standard deviation
        if len(self.price_history) >= self.MA_WINDOW // 2:
            ma = sum(self.price_history) / len(self.price_history)
            variance = sum((p - ma) ** 2 for p in self.price_history) / len(
                self.price_history
            )
            std_dev = sqrt(variance)

            # Determine upper and lower entry thresholds based on moving average and std dev
            upper_threshold = ma + self.ENTRY_THRESHOLD_STD_DEV * std_dev
            lower_threshold = ma - self.ENTRY_THRESHOLD_STD_DEV * std_dev

            # Set trade size and other parameters
            to_buy = self.limit - current_position
            to_sell = self.limit + current_position

            # Check if price crosses upper or lower threshold
            if current_mid_price > upper_threshold and order_depth.buy_orders:
                best_bid = max(order_depth.buy_orders.keys())
                best_bid_volume = order_depth.buy_orders[best_bid]
                qty_to_sell = min(self.TRADE_SIZE, best_bid_volume)
                if current_position - qty_to_sell >= -self.POSITION_LIMIT:
                    self.sell(best_bid, qty_to_sell, "mean_reversion_sell")

            elif (
                current_mid_price < lower_threshold and order_depth.sell_orders
            ):
                best_ask = min(order_depth.sell_orders.keys())
                best_ask_volume = abs(order_depth.sell_orders[best_ask])
                qty_to_buy = min(self.TRADE_SIZE, best_ask_volume)
                if current_position + qty_to_buy <= self.POSITION_LIMIT:
                    self.buy(best_ask, qty_to_buy, "mean_reversion_buy")

            # Neutralizing position if it deviates from the target
            position_after_mr_trades = current_position + to_buy - to_sell
            remaining_buy_capacity = (
                self.POSITION_LIMIT - position_after_mr_trades
            )
            remaining_sell_capacity = (
                self.POSITION_LIMIT + position_after_mr_trades
            )

            if (
                position_after_mr_trades > self.TARGET_INVENTORY_LEVEL
                and remaining_sell_capacity > 0
            ):
                qty_to_neutralize_max = self.NEUTRALIZE_RATE
                target_neutralize_price = round(ma + self.NEUTRALIZE_WIDTH)
                available_bids = {
                    p: v
                    for p, v in order_depth.buy_orders.items()
                    if p <= target_neutralize_price
                }
                if available_bids:
                    best_neutralize_bid = max(available_bids.keys())
                    available_volume = available_bids[best_neutralize_bid]
                    sell_amount = min(
                        qty_to_neutralize_max,
                        available_volume,
                        remaining_sell_capacity,
                    )
                    if sell_amount > 0:
                        self.sell(
                            best_neutralize_bid, sell_amount, "neutralize_sell"
                        )

            elif (
                position_after_mr_trades < -self.TARGET_INVENTORY_LEVEL
                and remaining_buy_capacity > 0
            ):
                qty_to_neutralize_max = self.NEUTRALIZE_RATE
                target_neutralize_price = round(ma - self.NEUTRALIZE_WIDTH)
                available_asks = {
                    p: abs(v)
                    for p, v in order_depth.sell_orders.items()
                    if p >= target_neutralize_price
                }
                if available_asks:
                    best_neutralize_ask = min(available_asks.keys())
                    available_volume = available_asks[best_neutralize_ask]
                    buy_amount = min(
                        qty_to_neutralize_max,
                        available_volume,
                        remaining_buy_capacity,
                    )
                    if buy_amount > 0:
                        self.buy(
                            best_neutralize_ask, buy_amount, "neutralize_buy"
                        )

    def save(self) -> JSON:
        return list(self.price_history)

    def load(self, data: JSON) -> None:
        self.price_history = deque(data, maxlen=self.MA_WINDOW)


EM = "EMERALDS"
TO = "TOMATOES"


class Trader:
    def __init__(self) -> None:

        limits = {}
        limits[EM] = 80
        limits[TO] = 80

        strategies = {}
        strategies[EM] = HybridResinStrategy(EM, limits[EM])
        # strategies[TO] = KelpStrategy(TO, limits[TO])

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
                logger.print(f"Loaded start for {symbol}")
                strategy.load(old_data[symbol])
            if symbol in state.order_depths:
                orders[symbol] = strategy.run(state)
            new_data[symbol] = strategy.save()

        trader_data = json.dumps(new_data, separators=(",", ":"))
        # n_o = {}
        # for key, val in orders.items():
        #     n_o[key] = []
        #     for order in val:
        #         n_o[key].append(
        #             Order(order.symbol, order.price, -order.quantity)
        #         )
        logger.print(f"{orders=}")
        logger.flush(state, orders, conversions, trader_data)
        return orders, conversions, trader_data
