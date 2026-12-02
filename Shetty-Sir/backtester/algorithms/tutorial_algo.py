import json
from typing import Any, Dict, List

import jsonpickle

from prosperity4bt.datamodel import (
    Listing,
    Observation,
    Order,
    OrderDepth,
    ProsperityEncoder,
    Symbol,
    Trade,
    TradingState,
)

# ─────────────────────────────────────────────
#  Constants
# ─────────────────────────────────────────────

OSMIUM  = "ASH_COATED_OSMIUM"
PEPPER  = "INTARIAN_PEPPER_ROOT"

OSMIUM_FAIR  = 10_000
OSMIUM_LIMIT = 80
PEPPER_LIMIT = 80

PEPPER_TREND_SLOPE     = 0.001
PEPPER_DAY0_OPEN       = 11998.5

AUCTION_TIMESTAMP = 999_900


class Logger:
    def __init__(self) -> None:
        self.logs = ""
        self.max_log_length = 3750

    def print(self, *objects: Any, sep: str = " ", end: str = "\n") -> None:
        self.logs += sep.join(map(str, objects)) + end

    def flush(self, state: TradingState, orders: dict[Symbol, list[Order]], conversions: int, trader_data: str) -> None:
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

        max_item_length = (self.max_log_length - base_length) // 3

        print(
            self.to_json(
                [
                    self.compress_state(state, self.truncate(state.traderData, max_item_length)),
                    self.compress_orders(orders),
                    conversions,
                    self.truncate(trader_data, max_item_length),
                    self.truncate(self.logs, max_item_length),
                ]
            )
        )

        self.logs = ""

    def compress_state(self, state: TradingState, trader_data: str) -> list[Any]:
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

    def compress_listings(self, listings: dict[Symbol, Listing]) -> list[list[Any]]:
        compressed = []
        for listing in listings.values():
            compressed.append([listing.symbol, listing.product, listing.denomination])
        return compressed

    def compress_order_depths(self, order_depths: dict[Symbol, OrderDepth]) -> dict[Symbol, list[Any]]:
        compressed = {}
        for symbol, order_depth in order_depths.items():
            compressed[symbol] = [order_depth.buy_orders, order_depth.sell_orders]
        return compressed

    def compress_trades(self, trades: dict[Symbol, list[Trade]]) -> list[list[Any]]:
        compressed = []
        for arr in trades.values():
            for trade in arr:
                compressed.append(
                    [trade.symbol, trade.price, trade.quantity, trade.buyer, trade.seller, trade.timestamp]
                )
        return compressed

    def compress_observations(self, observations: Observation) -> list[Any]:
        conversion_observations = {}
        for product, observation in observations.conversionObservations.items():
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

    def compress_orders(self, orders: dict[Symbol, list[Order]]) -> list[list[Any]]:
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


class Trader:

    def run(self, state: TradingState) -> tuple[dict[Symbol, list[Order]], int, str]:
        memory = self._load(state.traderData)
        result: Dict[str, List[Order]] = {}
        conversions = 0

        for product in state.order_depths:
            if product == OSMIUM:
                result[product] = self._osmium_orders(state, memory)
            elif product == PEPPER:
                result[product] = self._pepper_orders(state, memory)
            else:
                result[product] = []

        if state.timestamp >= AUCTION_TIMESTAMP:
            for product in state.order_depths:
                auction_orders = self._auction_orders(state, product)
                if auction_orders:
                    result[product] = auction_orders

        traderData = self._save(memory)
        logger.flush(state, result, conversions, traderData)
        return result, conversions, traderData

    # ══════════════════════════════════════════════════════════════════════
    #  OSMIUM — Aggressive Takes & Full-Volume Queue Jumping
    # ══════════════════════════════════════════════════════════════════════

    def _osmium_orders(self, state: TradingState, memory: dict) -> List[Order]:
        orders: List[Order] = []
        depth: OrderDepth = state.order_depths[OSMIUM]
        pos = state.position.get(OSMIUM, 0)

        buy_capacity  = OSMIUM_LIMIT - pos
        sell_capacity = OSMIUM_LIMIT + pos
        fair = OSMIUM_FAIR

        for ask_price in sorted(depth.sell_orders.keys()):
            if ask_price < fair:
                vol = min(-depth.sell_orders[ask_price], buy_capacity)
                if vol > 0:
                    orders.append(Order(OSMIUM, ask_price, vol))
                    buy_capacity -= vol
            else:
                break

        for bid_price in sorted(depth.buy_orders.keys(), reverse=True):
            if bid_price > fair:
                vol = min(depth.buy_orders[bid_price], sell_capacity)
                if vol > 0:
                    orders.append(Order(OSMIUM, bid_price, -vol))
                    sell_capacity -= vol
            else:
                break

        if depth.buy_orders and buy_capacity > 0:
            best_bid = max(depth.buy_orders.keys())
            our_bid = min(best_bid + 1, fair - 1)
            orders.append(Order(OSMIUM, our_bid, buy_capacity))

        if depth.sell_orders and sell_capacity > 0:
            best_ask = min(depth.sell_orders.keys())
            our_ask = max(best_ask - 1, fair + 1)
            orders.append(Order(OSMIUM, our_ask, -sell_capacity))

        return orders

    # ══════════════════════════════════════════════════════════════════════
    #  PEPPER — Accumulation Premium (+6) & Massive Hold Bias (+20)
    # ══════════════════════════════════════════════════════════════════════

    def _pepper_orders(self, state: TradingState, memory: dict) -> List[Order]:
        orders: List[Order] = []
        depth: OrderDepth = state.order_depths[PEPPER]
        pos = state.position.get(PEPPER, 0)
        ts  = state.timestamp

        buy_capacity  = PEPPER_LIMIT - pos
        sell_capacity = max(0, pos)

        fair = PEPPER_DAY0_OPEN + (PEPPER_TREND_SLOPE * ts)

        for ask_price in sorted(depth.sell_orders.keys()):
            if ask_price <= fair + 6:
                vol = min(-depth.sell_orders[ask_price], buy_capacity)
                if vol > 0:
                    orders.append(Order(PEPPER, ask_price, vol))
                    buy_capacity -= vol
            else:
                break

        for bid_price in sorted(depth.buy_orders.keys(), reverse=True):
            if bid_price > fair + 20:
                vol = min(depth.buy_orders[bid_price], sell_capacity)
                if vol > 0:
                    orders.append(Order(PEPPER, bid_price, -vol))
                    sell_capacity -= vol
            else:
                break

        if depth.buy_orders and buy_capacity > 0:
            best_bid = max(depth.buy_orders.keys())
            our_bid = min(best_bid + 1, int(fair) + 6)
            orders.append(Order(PEPPER, our_bid, buy_capacity))

        if depth.sell_orders and sell_capacity > 0:
            best_ask = min(depth.sell_orders.keys())
            our_ask = max(best_ask - 1, int(fair) + 20)
            orders.append(Order(PEPPER, our_ask, -sell_capacity))

        return orders

    # ══════════════════════════════════════════════════════════════════════
    #  AUCTION
    # ══════════════════════════════════════════════════════════════════════

    def _auction_orders(self, state: TradingState, product: str) -> List[Order]:
        depth: OrderDepth = state.order_depths[product]
        pos   = state.position.get(product, 0)

        if not depth.sell_orders and not depth.buy_orders:
            return []

        if product == OSMIUM:
            return self._osmium_auction(depth, pos)
        elif product == PEPPER:
            return self._pepper_auction(depth, pos)
        return []

    def _osmium_auction(self, depth: OrderDepth, pos: int) -> List[Order]:
        orders = []
        buy_capacity  = OSMIUM_LIMIT - pos
        sell_capacity = OSMIUM_LIMIT + pos
        total_buy_qty = 0

        for ask_price in sorted(depth.sell_orders.keys()):
            if ask_price >= OSMIUM_FAIR: break
            total_buy_qty += -depth.sell_orders[ask_price]

        qty = min(total_buy_qty, buy_capacity)
        if qty > 0: orders.append(Order(OSMIUM, OSMIUM_FAIR - 1, qty))

        if pos > 0:
            for bid_price in sorted(depth.buy_orders.keys(), reverse=True):
                if bid_price <= OSMIUM_FAIR: break
                offer_qty = min(depth.buy_orders[bid_price], pos, sell_capacity)
                if offer_qty > 0:
                    orders.append(Order(OSMIUM, bid_price, -offer_qty))
                    sell_capacity -= offer_qty
        return orders

    def _pepper_auction(self, depth: OrderDepth, pos: int) -> List[Order]:
        orders = []
        buy_capacity = PEPPER_LIMIT - pos
        asks_sorted = sorted(depth.sell_orders.keys())
        cumulative_vol = 0
        safe_qty   = 0
        safe_price = asks_sorted[0] if asks_sorted else None

        for i, ask_price in enumerate(asks_sorted):
            level_vol = -depth.sell_orders[ask_price]
            next_is_huge = False
            if i + 1 < len(asks_sorted):
                next_price = asks_sorted[i + 1]
                if -depth.sell_orders[next_price] > level_vol * 3:
                    next_is_huge = True

            if not next_is_huge:
                cumulative_vol += level_vol
                safe_qty = cumulative_vol
                safe_price = ask_price
            else:
                partial = max(0, level_vol - 1)
                safe_qty = cumulative_vol + partial
                safe_price = ask_price
                break

        final_qty = min(safe_qty, buy_capacity)
        if final_qty > 0 and safe_price is not None:
            orders.append(Order(PEPPER, safe_price, final_qty))
        return orders

    # ══════════════════════════════════════════════════════════════════════
    #  State helpers
    # ══════════════════════════════════════════════════════════════════════

    def _load(self, raw: str) -> dict:
        if not raw or raw == "SAMPLE": return {}
        try: return jsonpickle.decode(raw)
        except Exception: return {}

    def _save(self, memory: dict) -> str:
        try: return jsonpickle.encode(memory)
        except Exception: return "{}"
