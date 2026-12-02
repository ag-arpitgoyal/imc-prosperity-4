from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional

from datamodel import Order, OrderDepth, TradingState, ProsperityEncoder


class Logger:
    def __init__(self) -> None:
        self.logs = ""
        self.max_log_length = 3750

    def print(self, *objects, sep=" ", end="\n"):
        self.logs += sep.join(map(str, objects)) + end

    def flush(self, state, orders, conversions, trader_data):
        base_length = len(self.to_json([
            self.compress_state(state, ""), self.compress_orders(orders),
            conversions, "", "",
        ]))
        mil = max(0, (self.max_log_length - base_length) // 3)
        print(self.to_json([
            self.compress_state(state, self.truncate(state.traderData, mil)),
            self.compress_orders(orders), conversions,
            self.truncate(trader_data, mil),
            self.truncate(self.logs, mil),
        ]))
        self.logs = ""

    def compress_state(self, state, td):
        return [state.timestamp, td,
                [[l.symbol, l.product, l.denomination] for l in state.listings.values()],
                {s: [d.buy_orders, d.sell_orders] for s, d in state.order_depths.items()},
                self._ct(state.own_trades), self._ct(state.market_trades),
                state.position, self._co(state.observations)]

    def _ct(self, trades):
        c = []
        for arr in trades.values():
            for t in arr:
                c.append([t.symbol, t.price, t.quantity, t.buyer, t.seller, t.timestamp])
        return c

    def _co(self, obs):
        co = {}
        for p, o in obs.conversionObservations.items():
            co[p] = [o.bidPrice, o.askPrice, o.transportFees, o.exportTariff,
                     o.importTariff, getattr(o, 'sugarPrice', 0), getattr(o, 'sunlightIndex', 0)]
        return [obs.plainValueObservations, co]

    def compress_orders(self, orders):
        return [[o.symbol, o.price, o.quantity] for arr in orders.values() for o in arr]

    def to_json(self, value):
        return json.dumps(value, cls=ProsperityEncoder, separators=(",", ":"))

    def truncate(self, value, max_length):
        if max_length <= 0:
            return ""
        lo, hi = 0, min(len(value), max_length)
        out = ""
        while lo <= hi:
            m = (lo + hi) // 2
            c = value[:m]
            if len(c) < len(value):
                c += "..."
            if len(json.dumps(c)) <= max_length:
                out = c
                lo = m + 1
            else:
                hi = m - 1
        return out


logger = Logger()

# ─── CONSTANTS ───────────────────────────────────────────────────────────────

LIMIT = 10

PEBBLES = ("PEBBLES_XS", "PEBBLES_S", "PEBBLES_M", "PEBBLES_L", "PEBBLES_XL")
PEBBLES_SUM = 50000.0
PEBBLES_SET = set(PEBBLES)

FAIR_ALPHA = 0.12

ALL_PRODUCTS = [
    "GALAXY_SOUNDS_BLACK_HOLES", "GALAXY_SOUNDS_DARK_MATTER",
    "GALAXY_SOUNDS_PLANETARY_RINGS", "GALAXY_SOUNDS_SOLAR_FLAMES",
    "GALAXY_SOUNDS_SOLAR_WINDS",
    "MICROCHIP_CIRCLE", "MICROCHIP_OVAL", "MICROCHIP_RECTANGLE",
    "MICROCHIP_SQUARE", "MICROCHIP_TRIANGLE",
    "OXYGEN_SHAKE_CHOCOLATE", "OXYGEN_SHAKE_EVENING_BREATH",
    "OXYGEN_SHAKE_GARLIC", "OXYGEN_SHAKE_MINT", "OXYGEN_SHAKE_MORNING_BREATH",
    "PANEL_1X2", "PANEL_1X4", "PANEL_2X2", "PANEL_2X4", "PANEL_4X4",
    "PEBBLES_L", "PEBBLES_M", "PEBBLES_S", "PEBBLES_XL", "PEBBLES_XS",
    "ROBOT_DISHES", "ROBOT_IRONING", "ROBOT_LAUNDRY",
    "ROBOT_MOPPING", "ROBOT_VACUUMING",
    "SLEEP_POD_COTTON", "SLEEP_POD_LAMB_WOOL", "SLEEP_POD_NYLON",
    "SLEEP_POD_POLYESTER", "SLEEP_POD_SUEDE",
    "SNACKPACK_CHOCOLATE", "SNACKPACK_PISTACHIO", "SNACKPACK_RASPBERRY",
    "SNACKPACK_STRAWBERRY", "SNACKPACK_VANILLA",
    "TRANSLATOR_ASTRO_BLACK", "TRANSLATOR_ECLIPSE_CHARCOAL",
    "TRANSLATOR_GRAPHITE_MIST", "TRANSLATOR_SPACE_GRAY", "TRANSLATOR_VOID_BLUE",
    "UV_VISOR_AMBER", "UV_VISOR_MAGENTA", "UV_VISOR_ORANGE",
    "UV_VISOR_RED", "UV_VISOR_YELLOW",
]

ML_CONFIG = {
    "OXYGEN_SHAKE_GARLIC": {
        "q": 0.60,
        "mean": [0.1818181818, 0.3631363136, 0.904490449, 1.8104310431,
                 14.0453045305, -0.0034726759, 18.2591259126, -18.2854285429],
        "scale": [11.1317782543, 15.7824207169, 25.2089384524, 35.8075244898,
                  1.5074730353, 0.2978849111, 4.4281510056, 4.381330654],
        "coef": [0.0065544877, 0.0133072666, -0.0051592792, -0.0042823853,
                 -0.0264587087, 0.0199232035, 0.1458620188, 0.1409653857],
        "intercept": 0.0001534159,
    },
}

MEAN_REVERT_PRODUCTS = {"ROBOT_IRONING"}

# Directional MM: microprice + inventory-skewed quoting with a target position bias.
# These are products where a directional bet significantly outperforms penny-quoting.
DIRECTIONAL_MM_CFG = {
    "PEBBLES_XL":        {"size": 4, "min_half": 4, "inv_skew": 15, "target_pos": +5},
    "MICROCHIP_OVAL":    {"size": 4, "min_half": 3, "inv_skew": 15, "target_pos": -10},
    "SLEEP_POD_COTTON":  {"size": 4, "min_half": 3, "inv_skew": 15, "target_pos": +10},
    "SLEEP_POD_POLYESTER": {"size": 4, "min_half": 3, "inv_skew": 15, "target_pos": +10},
    "TRANSLATOR_SPACE_GRAY": {"size": 4, "min_half": 3, "inv_skew": 15, "target_pos": -5},
    "ROBOT_LAUNDRY":     {"size": 6, "min_half": 2, "inv_skew": 4, "target_pos": -5},
    "PEBBLES_XS":        {"size": 4, "min_half": 3, "inv_skew": 15, "target_pos": -5},
}

# Products handled by dedicated strategies (not generic penny-quoting)
SPECIAL_PRODUCTS = {
    "OXYGEN_SHAKE_MINT",
    "ROBOT_VACUUMING",
    "GALAXY_SOUNDS_BLACK_HOLES",
    "GALAXY_SOUNDS_DARK_MATTER",
    "GALAXY_SOUNDS_PLANETARY_RINGS",
    "GALAXY_SOUNDS_SOLAR_FLAMES",
    "GALAXY_SOUNDS_SOLAR_WINDS",
    "UV_VISOR_AMBER",
    "SLEEP_POD_LAMB_WOOL",
}

# Products that consistently lose money — don't penny-quote
BLACKLIST = {
    "PANEL_1X2",
    "PEBBLES_M",
    "ROBOT_MOPPING",
    "PANEL_4X4",
    "TRANSLATOR_GRAPHITE_MIST",
}

EMA_FAIR_PRODUCTS = {
    "OXYGEN_SHAKE_CHOCOLATE",
    "OXYGEN_SHAKE_EVENING_BREATH",
    "SLEEP_POD_NYLON",
    "SLEEP_POD_POLYESTER",
    "SLEEP_POD_SUEDE",
    "SLEEP_POD_COTTON",
    "MICROCHIP_SQUARE",
    "MICROCHIP_RECTANGLE",
    "MICROCHIP_TRIANGLE",
    "MICROCHIP_OVAL",
    "TRANSLATOR_ECLIPSE_CHARCOAL",
    "TRANSLATOR_ASTRO_BLACK",
    "TRANSLATOR_VOID_BLUE",
    "UV_VISOR_ORANGE",
    "UV_VISOR_RED",
    "UV_VISOR_YELLOW",
    "SNACKPACK_CHOCOLATE",
    "SNACKPACK_PISTACHIO",
    "SNACKPACK_RASPBERRY",
    "SNACKPACK_STRAWBERRY",
    "SNACKPACK_VANILLA",
    "PANEL_1X4",
    "PANEL_2X4",
    "PANEL_2X2",
    "ROBOT_DISHES",
    "ROBOT_LAUNDRY",
    "PEBBLES_L",
}


# ─── HELPERS ─────────────────────────────────────────────────────────────────

def best_bid_ask(depth: OrderDepth):
    if not depth.buy_orders or not depth.sell_orders:
        return None
    bid = max(depth.buy_orders)
    ask = min(depth.sell_orders)
    if bid >= ask:
        return None
    return bid, ask


def get_mid(depth: OrderDepth) -> Optional[float]:
    bba = best_bid_ask(depth)
    if bba is None:
        return None
    return (bba[0] + bba[1]) / 2.0


def load_data(raw: str) -> Dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def dump_data(data: Dict) -> str:
    return json.dumps(data, separators=(",", ":"))


# ─── TRADER ──────────────────────────────────────────────────────────────────

class Trader:
    def __init__(self):
        pass

    def run(self, state: TradingState):
        data = load_data(state.traderData)
        result: Dict[str, List[Order]] = {}

        # Run dedicated strategies first
        self._trade_oxygen_shake_mint(state, result, data)
        self._trade_black_holes(state, result, data)
        self._trade_dark_matter(state, result, data)
        self._trade_planetary_rings(state, result, data)
        self._trade_solar_flames(state, result, data)
        self._trade_solar_winds(state, result, data)
        self._trade_uv_visor_amber(state, result, data)
        self._trade_sleep_pod_lamb_wool(state, result, data)
        self._trade_robot_vacuuming(state, result, data)

        for sym in ALL_PRODUCTS:
            if sym in SPECIAL_PRODUCTS or sym in BLACKLIST:
                continue
            if sym in result:
                continue

            depth = state.order_depths.get(sym)
            if depth is None:
                continue
            bba = best_bid_ask(depth)
            if bba is None:
                continue

            bid, ask = bba
            pos = state.position.get(sym, 0)

            if sym in ML_CONFIG:
                ml_orders = self._ml_trade(data, sym, depth, pos, bid, ask)
                if ml_orders:
                    result[sym] = ml_orders
                continue

            if sym in MEAN_REVERT_PRODUCTS:
                mr_orders = self._mean_reversion(data, sym, depth, pos, bid, ask)
                if mr_orders:
                    result[sym] = mr_orders
                continue

            if sym in DIRECTIONAL_MM_CFG:
                dir_orders = self._directional_mm(data, sym, depth, pos, bid, ask)
                if dir_orders:
                    result[sym] = dir_orders
                continue

            orders = self._penny_mm(sym, depth, pos, bid, ask)
            if orders:
                result[sym] = orders

        trader_data = dump_data(data)
        logger.flush(state, result, 0, trader_data)
        return result, 0, trader_data

    # ─── OXYGEN_SHAKE_MINT (EMA crossover mean reversion, +52k) ──────────

    def _trade_oxygen_shake_mint(self, state: TradingState, result: dict, data: dict) -> None:
        product = "OXYGEN_SHAKE_MINT"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        best_bid_volume = order_depth.buy_orders[best_bid]
        best_ask_volume = -order_depth.sell_orders[best_ask]
        mid = (best_bid + best_ask) / 2
        spread = best_ask - best_bid

        FAST_ALPHA = 0.15
        SLOW_ALPHA = 0.01
        VOL_ALPHA = 0.003
        BASE_THRESHOLD = 120
        VOL_MULT = 0.5
        MAX_SPREAD = 20

        fast_key = "oxygen_mint_fast"
        slow_key = "oxygen_mint_slow"
        vol_key = "oxygen_mint_signal_vol"

        fast = data.get(fast_key, mid)
        slow = data.get(slow_key, mid)
        signal_vol = data.get(vol_key, 0)

        fast = (1 - FAST_ALPHA) * fast + FAST_ALPHA * mid
        slow = (1 - SLOW_ALPHA) * slow + SLOW_ALPHA * mid
        signal = slow - fast
        signal_vol = (1 - VOL_ALPHA) * signal_vol + VOL_ALPHA * abs(signal)

        data[fast_key] = fast
        data[slow_key] = slow
        data[vol_key] = signal_vol

        threshold = BASE_THRESHOLD + VOL_MULT * signal_vol
        position = state.position.get(product, 0)

        orders: List[Order] = []

        if spread > MAX_SPREAD:
            result[product] = orders
            return

        target_position = position
        if signal > threshold:
            target_position = LIMIT
        elif signal < -threshold:
            target_position = -LIMIT

        if target_position > position:
            buy_quantity = min(target_position - position, LIMIT - position, best_ask_volume)
            if buy_quantity > 0:
                orders.append(Order(product, best_ask, buy_quantity))
        elif target_position < position:
            sell_quantity = min(position - target_position, LIMIT + position, best_bid_volume)
            if sell_quantity > 0:
                orders.append(Order(product, best_bid, -sell_quantity))

        result[product] = orders

    # ─── GALAXY_SOUNDS_BLACK_HOLES (trend following, +34k) ───────────────

    def _trade_black_holes(self, state: TradingState, result: dict, data: dict) -> None:
        product = "GALAXY_SOUNDS_BLACK_HOLES"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid = (best_bid + best_ask) / 2
        position = state.position.get(product, 0)

        key = "black_holes_state"
        if state.timestamp == 0 or key not in data:
            data[key] = {"fast_ema": mid, "slow_ema": mid, "history": []}

        info = data[key]

        FAST_SPAN = 120
        SLOW_SPAN = 400
        MOMENTUM_WINDOW = 80

        fast_alpha = 2 / (FAST_SPAN + 1)
        slow_alpha = 2 / (SLOW_SPAN + 1)

        info["fast_ema"] = (1 - fast_alpha) * info["fast_ema"] + fast_alpha * mid
        info["slow_ema"] = (1 - slow_alpha) * info["slow_ema"] + slow_alpha * mid

        history = info.get("history", [])
        history.append(mid)
        if len(history) > MOMENTUM_WINDOW + 1:
            history = history[-(MOMENTUM_WINDOW + 1):]
        info["history"] = history

        trend = info["fast_ema"] - info["slow_ema"]
        momentum = mid - history[0] if len(history) > MOMENTUM_WINDOW else 0

        if trend < -240 and momentum < -240:
            target_position = 0
        elif trend < -120 and momentum < -120:
            target_position = 5
        else:
            target_position = LIMIT

        BUY_SIZE = 5
        SELL_SIZE = 3
        orders: List[Order] = []

        if position < target_position:
            buy_quantity = min(BUY_SIZE, target_position - position, LIMIT - position)
            if buy_quantity > 0:
                orders.append(Order(product, best_ask, buy_quantity))
        elif position > target_position:
            sell_quantity = min(SELL_SIZE, position - target_position, position + LIMIT)
            if sell_quantity > 0:
                orders.append(Order(product, best_bid, -sell_quantity))

        result[product] = orders

    # ─── GALAXY_SOUNDS_DARK_MATTER (seasonality, +28.5k) ─────────────────

    def _trade_dark_matter(self, state: TradingState, result: dict, data: dict) -> None:
        product = "GALAXY_SOUNDS_DARK_MATTER"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        orders: List[Order] = []
        position = state.position.get(product, 0)
        timestamp = state.timestamp

        if timestamp < 325000:
            target_position = -LIMIT
        elif timestamp < 375000:
            target_position = 0
        else:
            target_position = LIMIT

        diff = target_position - position

        if diff > 0 and order_depth.sell_orders:
            buy_qty = diff
            for ask_price in sorted(order_depth.sell_orders.keys()):
                if buy_qty <= 0:
                    break
                ask_volume = abs(order_depth.sell_orders[ask_price])
                quantity = min(buy_qty, ask_volume)
                if quantity > 0:
                    orders.append(Order(product, ask_price, quantity))
                    buy_qty -= quantity

        elif diff < 0 and order_depth.buy_orders:
            sell_qty = -diff
            for bid_price in sorted(order_depth.buy_orders.keys(), reverse=True):
                if sell_qty <= 0:
                    break
                bid_volume = abs(order_depth.buy_orders[bid_price])
                quantity = min(sell_qty, bid_volume)
                if quantity > 0:
                    orders.append(Order(product, bid_price, -quantity))
                    sell_qty -= quantity

        result[product] = orders

    # ─── GALAXY_SOUNDS_PLANETARY_RINGS (trend + MM, +29k) ────────────────

    def _trade_planetary_rings(self, state: TradingState, result: dict, data: dict) -> None:
        product = "GALAXY_SOUNDS_PLANETARY_RINGS"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        position = state.position.get(product, 0)
        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid = (best_bid + best_ask) / 2
        spread = best_ask - best_bid

        key = "planetary_rings"
        if key not in data:
            data[key] = {"fast": mid, "slow": mid, "vol": 10.0, "last_mid": mid}

        pd = data[key]
        FAST_ALPHA = 0.004
        SLOW_ALPHA = 0.0015
        VOL_ALPHA = 0.05

        pd["fast"] = pd["fast"] + FAST_ALPHA * (mid - pd["fast"])
        pd["slow"] = pd["slow"] + SLOW_ALPHA * (mid - pd["slow"])
        change = abs(mid - pd["last_mid"])
        pd["vol"] = pd["vol"] + VOL_ALPHA * (change - pd["vol"])
        trend = pd["fast"] - pd["slow"]
        pd["last_mid"] = mid

        fair = mid + 1.0 * trend - 1.25 * position
        TAKE_EDGE = max(3, int(pd["vol"] * 0.35))

        buy_capacity = LIMIT - position
        sell_capacity = LIMIT + position
        orders: List[Order] = []

        if buy_capacity > 0:
            for ask_price in sorted(order_depth.sell_orders.keys()):
                ask_volume = -order_depth.sell_orders[ask_price]
                if ask_price <= fair - TAKE_EDGE:
                    quantity = min(buy_capacity, ask_volume)
                    if quantity > 0:
                        orders.append(Order(product, ask_price, quantity))
                        buy_capacity -= quantity
                        position += quantity
                if buy_capacity <= 0:
                    break

        if sell_capacity > 0:
            for bid_price in sorted(order_depth.buy_orders.keys(), reverse=True):
                bid_volume = order_depth.buy_orders[bid_price]
                if bid_price >= fair + TAKE_EDGE:
                    quantity = min(sell_capacity, bid_volume)
                    if quantity > 0:
                        orders.append(Order(product, bid_price, -quantity))
                        sell_capacity -= quantity
                        position -= quantity
                if sell_capacity <= 0:
                    break

        buy_capacity = LIMIT - position
        sell_capacity = LIMIT + position

        if spread >= 8:
            FAIR_EDGE = 2
            buy_price = min(best_bid + 1, math.floor(fair - FAIR_EDGE))
            sell_price = max(best_ask - 1, math.ceil(fair + FAIR_EDGE))

            if buy_price >= sell_price:
                buy_price = best_bid
                sell_price = best_ask

            if trend > 12:
                buy_size = 3
                sell_size = 1
            elif trend < -12:
                buy_size = 1
                sell_size = 3
            else:
                buy_size = 2
                sell_size = 2

            if position > 5:
                buy_size = 1
            if position < -5:
                sell_size = 1

            if buy_capacity > 0 and buy_price < best_ask:
                quantity = min(buy_size, buy_capacity)
                if quantity > 0:
                    orders.append(Order(product, int(buy_price), quantity))

            if sell_capacity > 0 and sell_price > best_bid:
                quantity = min(sell_size, sell_capacity)
                if quantity > 0:
                    orders.append(Order(product, int(sell_price), -quantity))

        result[product] = orders

    # ─── GALAXY_SOUNDS_SOLAR_FLAMES (EMA mean reversion, +20k) ───────────

    def _trade_solar_flames(self, state: TradingState, result: dict, data: dict) -> None:
        product = "GALAXY_SOUNDS_SOLAR_FLAMES"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        best_bid_volume = order_depth.buy_orders[best_bid]
        best_ask_volume = -order_depth.sell_orders[best_ask]
        mid = (best_bid + best_ask) / 2
        position = state.position.get(product, 0)

        SLOW_ALPHA = 0.01
        FAST_ALPHA = 0.12
        ENTRY_EDGE = 100
        TREND_BLOCK = 100
        ORDER_SIZE = 2
        INVENTORY_SKEW = 0.4

        slow_key = "solar_flames_slow"
        fast_key = "solar_flames_fast"

        slow_fair = data.get(slow_key, mid)
        fast_fair = data.get(fast_key, mid)

        trend = fast_fair - slow_fair
        fair = slow_fair - INVENTORY_SKEW * position

        can_buy = LIMIT - position
        can_sell = LIMIT + position

        orders: List[Order] = []

        if best_ask <= fair - ENTRY_EDGE and trend > -TREND_BLOCK:
            buy_quantity = min(ORDER_SIZE, can_buy, best_ask_volume)
            if buy_quantity > 0:
                orders.append(Order(product, best_ask, buy_quantity))

        if best_bid >= fair + ENTRY_EDGE and trend < TREND_BLOCK:
            sell_quantity = min(ORDER_SIZE, can_sell, best_bid_volume)
            if sell_quantity > 0:
                orders.append(Order(product, best_bid, -sell_quantity))

        data[slow_key] = (1 - SLOW_ALPHA) * slow_fair + SLOW_ALPHA * mid
        data[fast_key] = (1 - FAST_ALPHA) * fast_fair + FAST_ALPHA * mid

        result[product] = orders

    # ─── GALAXY_SOUNDS_SOLAR_WINDS (microprice + MM, +10.7k) ─────────────

    def _trade_solar_winds(self, state: TradingState, result: dict, data: dict) -> None:
        product = "GALAXY_SOUNDS_SOLAR_WINDS"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        if best_bid >= best_ask:
            return

        bid_vol = abs(order_depth.buy_orders[best_bid])
        ask_vol = abs(order_depth.sell_orders[best_ask])
        mid = (best_bid + best_ask) / 2
        spread = best_ask - best_bid
        position = state.position.get(product, 0)

        memory = data.get(product, {})
        fast = memory.get("fast", mid)
        slow = memory.get("slow", mid)
        vol = memory.get("vol", spread)
        last_mid = memory.get("last_mid", mid)

        fast = 0.35 * mid + 0.65 * fast
        slow = 0.04 * mid + 0.96 * slow
        move = abs(mid - last_mid)
        vol = 0.12 * move + 0.88 * vol

        memory["fast"] = fast
        memory["slow"] = slow
        memory["vol"] = vol
        memory["last_mid"] = mid
        data[product] = memory

        total_top_volume = max(1, bid_vol + ask_vol)
        micro_price = (best_ask * bid_vol + best_bid * ask_vol) / total_top_volume
        micro_bias = micro_price - mid
        trend = fast - slow

        fair = mid + 1.15 * micro_bias + 0.06 * trend - 0.75 * position

        buy_capacity = LIMIT - position
        sell_capacity = LIMIT + position
        orders: List[Order] = []

        take_edge = max(9.0, min(15.0, 0.95 * vol))

        if buy_capacity > 0 and best_ask <= fair - take_edge:
            qty = min(buy_capacity, ask_vol, 2)
            if qty > 0:
                orders.append(Order(product, best_ask, qty))
                buy_capacity -= qty
                position += qty

        if sell_capacity > 0 and best_bid >= fair + take_edge:
            qty = min(sell_capacity, bid_vol, 2)
            if qty > 0:
                orders.append(Order(product, best_bid, -qty))
                sell_capacity -= qty
                position -= qty

        buy_capacity = LIMIT - position
        sell_capacity = LIMIT + position

        passive_edge = max(4.0, min(7.0, 0.45 * vol + 1.0))
        buy_price = min(best_bid + 1, int(round(fair - passive_edge)))
        sell_price = max(best_ask - 1, int(round(fair + passive_edge)))
        buy_price = min(buy_price, best_ask - 1)
        sell_price = max(sell_price, best_bid + 1)

        if position >= 7:
            buy_size, sell_size = 1, 4
        elif position <= -7:
            buy_size, sell_size = 4, 1
        elif position > 2:
            buy_size, sell_size = 2, 3
        elif position < -2:
            buy_size, sell_size = 3, 2
        else:
            buy_size, sell_size = 3, 3

        if buy_capacity > 0 and buy_price < best_ask:
            qty = min(buy_capacity, buy_size)
            if qty > 0:
                orders.append(Order(product, buy_price, qty))

        if sell_capacity > 0 and sell_price > best_bid:
            qty = min(sell_capacity, sell_size)
            if qty > 0:
                orders.append(Order(product, sell_price, -qty))

        result[product] = orders

    # ─── UV_VISOR_AMBER (short bias with trailing stop, +34k) ────────────

    def _trade_uv_visor_amber(self, state: TradingState, result: dict, data: dict) -> None:
        product = "UV_VISOR_AMBER"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        best_bid_volume = order_depth.buy_orders[best_bid]
        best_ask_volume = abs(order_depth.sell_orders[best_ask])
        mid = (best_bid + best_ask) / 2
        position = state.position.get(product, 0)

        TRAIL_REBOUND = 300
        TAKE_PROFIT = 600
        COOLDOWN_TICKS = 100
        LAST_ENTRY_TIMESTAMP = 850000

        if "uv_amber" not in data:
            data["uv_amber"] = {
                "lowest_mid": None, "avg_short": None,
                "cooldown": 0, "last_timestamp": None
            }

        d = data["uv_amber"]

        if d.get("last_timestamp") is not None and state.timestamp < d["last_timestamp"]:
            d["lowest_mid"] = None
            d["avg_short"] = None
            d["cooldown"] = 0

        d["last_timestamp"] = state.timestamp

        if d.get("cooldown", 0) > 0:
            d["cooldown"] -= 1

        orders: List[Order] = []

        if position > 0:
            sell_qty = min(position, best_bid_volume)
            if sell_qty > 0:
                orders.append(Order(product, best_bid, -sell_qty))
            result[product] = orders
            return

        if position < 0:
            if d.get("lowest_mid") is None:
                d["lowest_mid"] = mid
            else:
                d["lowest_mid"] = min(d["lowest_mid"], mid)
            if d.get("avg_short") is None:
                d["avg_short"] = mid
        else:
            d["lowest_mid"] = None
            d["avg_short"] = None

        if position < 0:
            lowest_mid = d.get("lowest_mid", mid)
            avg_short = d.get("avg_short", mid)
            rebound_from_low = mid - lowest_mid
            profit_from_entry = avg_short - mid

            should_cover = profit_from_entry >= TAKE_PROFIT or rebound_from_low >= TRAIL_REBOUND

            if should_cover:
                buy_qty = min(-position, best_ask_volume)
                if buy_qty > 0:
                    orders.append(Order(product, best_ask, buy_qty))
                    d["cooldown"] = COOLDOWN_TICKS
                    d["lowest_mid"] = None
                    d["avg_short"] = None
                result[product] = orders
                return

        if d.get("cooldown", 0) <= 0 and state.timestamp <= LAST_ENTRY_TIMESTAMP and position > -LIMIT:
            sell_capacity = LIMIT + position
            sell_qty = min(sell_capacity, best_bid_volume, 10)
            if sell_qty > 0:
                orders.append(Order(product, best_bid, -sell_qty))
                current_short_size = max(0, -position)
                old_avg = d.get("avg_short")
                if old_avg is None or current_short_size == 0:
                    d["avg_short"] = best_bid
                else:
                    d["avg_short"] = (
                        old_avg * current_short_size + best_bid * sell_qty
                    ) / (current_short_size + sell_qty)
                if d.get("lowest_mid") is None:
                    d["lowest_mid"] = mid
                else:
                    d["lowest_mid"] = min(d["lowest_mid"], mid)

        result[product] = orders

    # ─── PEBBLES_XL basket (package take + passive, +7k) ─────────────────

    def _trade_pebbles_basket(self, state: TradingState, result: dict, data: dict) -> None:
        BASKET_FAIR = 50000
        TAKE_EDGE = 2
        TAKE_SIZE = 1
        PASSIVE_EDGE = 15
        PASSIVE_SIZE = 2
        SOFT_LIMIT = 6

        # PEBBLES_S stays penny-quoted (better at 46k), so exclude from basket
        basket_products = ["PEBBLES_XS", "PEBBLES_S", "PEBBLES_M", "PEBBLES_L", "PEBBLES_XL"]

        info = {}
        for product in basket_products:
            if product not in state.order_depths:
                return
            depth = state.order_depths[product]
            if not depth.buy_orders or not depth.sell_orders:
                return
            bb = max(depth.buy_orders.keys())
            ba = min(depth.sell_orders.keys())
            if product not in result:
                result[product] = []
            info[product] = {
                "depth": depth,
                "best_bid": bb,
                "best_ask": ba,
                "best_bid_volume": depth.buy_orders[bb],
                "best_ask_volume": -depth.sell_orders[ba],
                "mid": (bb + ba) / 2,
                "position": state.position.get(product, 0),
            }

        positions = {p: info[p]["position"] for p in basket_products}
        avg_position = sum(positions.values()) / len(basket_products)

        best_ask_sum = sum(info[p]["best_ask"] for p in basket_products)
        best_bid_sum = sum(info[p]["best_bid"] for p in basket_products)

        take_buy_edge = BASKET_FAIR - best_ask_sum
        take_sell_edge = best_bid_sum - BASKET_FAIR

        buy_room = min(LIMIT - positions[p] for p in basket_products)
        sell_room = min(LIMIT + positions[p] for p in basket_products)

        max_take_buy_qty = min(
            TAKE_SIZE, buy_room,
            min(info[p]["best_ask_volume"] for p in basket_products),
        )
        max_take_sell_qty = min(
            TAKE_SIZE, sell_room,
            min(info[p]["best_bid_volume"] for p in basket_products),
        )

        if take_buy_edge >= TAKE_EDGE and max_take_buy_qty > 0 and avg_position < SOFT_LIMIT:
            for product in basket_products:
                result[product].append(
                    Order(product, info[product]["best_ask"], max_take_buy_qty)
                )
            return

        if take_sell_edge >= TAKE_EDGE and max_take_sell_qty > 0 and avg_position > -SOFT_LIMIT:
            for product in basket_products:
                result[product].append(
                    Order(product, info[product]["best_bid"], -max_take_sell_qty)
                )
            return

        # Passive package quoting
        passive_bid_prices = {}
        passive_ask_prices = {}

        for product in basket_products:
            bb = info[product]["best_bid"]
            ba = info[product]["best_ask"]
            bid_price = bb + 1
            ask_price = ba - 1
            if bid_price >= ba:
                bid_price = bb
            if ask_price <= bb:
                ask_price = ba
            passive_bid_prices[product] = bid_price
            passive_ask_prices[product] = ask_price

        passive_bid_sum = sum(passive_bid_prices[p] for p in basket_products)
        passive_ask_sum = sum(passive_ask_prices[p] for p in basket_products)
        passive_buy_edge = BASKET_FAIR - passive_bid_sum
        passive_sell_edge = passive_ask_sum - BASKET_FAIR

        passive_buy_qty = min(PASSIVE_SIZE, buy_room)
        passive_sell_qty = min(PASSIVE_SIZE, sell_room)

        if passive_buy_edge >= PASSIVE_EDGE and passive_buy_qty > 0 and avg_position < SOFT_LIMIT:
            for product in basket_products:
                result[product].append(
                    Order(product, passive_bid_prices[product], passive_buy_qty)
                )

        if passive_sell_edge >= PASSIVE_EDGE and passive_sell_qty > 0 and avg_position > -SOFT_LIMIT:
            for product in basket_products:
                result[product].append(
                    Order(product, passive_ask_prices[product], -passive_sell_qty)
                )

    # ─── SLEEP_POD_LAMB_WOOL (momentum, +13k) ────────────────────────────

    def _trade_sleep_pod_lamb_wool(self, state: TradingState, result: dict, data: dict) -> None:
        product = "SLEEP_POD_LAMB_WOOL"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        position = state.position.get(product, 0)
        FAST_ALPHA = 0.02
        SLOW_ALPHA = 0.001
        ENTRY_SIGNAL = 100
        EXIT_SIGNAL = 5

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        best_bid_volume = order_depth.buy_orders[best_bid]
        best_ask_volume = -order_depth.sell_orders[best_ask]
        mid = (best_bid + best_ask) / 2

        key = "sleep_pod_lamb_wool"
        if key not in data:
            data[key] = {"fast": mid, "slow": mid}

        fast = data[key]["fast"]
        slow = data[key]["slow"]
        fast = fast + FAST_ALPHA * (mid - fast)
        slow = slow + SLOW_ALPHA * (mid - slow)
        signal = fast - slow
        data[key]["fast"] = fast
        data[key]["slow"] = slow

        orders: List[Order] = []

        if signal > ENTRY_SIGNAL and position < LIMIT:
            buy_qty = min(10, best_ask_volume, LIMIT - position)
            if buy_qty > 0:
                orders.append(Order(product, best_ask, buy_qty))

        elif signal < -ENTRY_SIGNAL and position > -LIMIT:
            sell_qty = min(10, best_bid_volume, position + LIMIT)
            if sell_qty > 0:
                orders.append(Order(product, best_bid, -sell_qty))

        elif position > 0 and signal < EXIT_SIGNAL:
            sell_qty = min(10, best_bid_volume, position)
            if sell_qty > 0:
                orders.append(Order(product, best_bid, -sell_qty))

        elif position < 0 and signal > -EXIT_SIGNAL:
            buy_qty = min(10, best_ask_volume, -position)
            if buy_qty > 0:
                orders.append(Order(product, best_ask, buy_qty))

        result[product] = orders

    # ─── ROBOT_VACUUMING (EMA trend following, +10.4k) ───────────────────

    def _trade_robot_vacuuming(self, state: TradingState, result: dict, data: dict) -> None:
        product = "ROBOT_VACUUMING"
        if product not in state.order_depths:
            return

        order_depth = state.order_depths[product]
        if not order_depth.buy_orders or not order_depth.sell_orders:
            return

        ALPHA_FAST = 0.03
        ALPHA_SLOW = 0.008

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid = (best_bid + best_ask) / 2

        rv_key = "robot_vacuuming"
        if rv_key not in data:
            data[rv_key] = {"ema_fast": mid, "ema_slow": mid}

        pdata = data[rv_key]
        pdata["ema_fast"] = ALPHA_FAST * mid + (1 - ALPHA_FAST) * pdata["ema_fast"]
        pdata["ema_slow"] = ALPHA_SLOW * mid + (1 - ALPHA_SLOW) * pdata["ema_slow"]

        trend_signal = pdata["ema_fast"] - pdata["ema_slow"]

        if trend_signal > 0:
            target_position = LIMIT
        elif trend_signal < 0:
            target_position = -LIMIT
        else:
            target_position = 0

        current_position = state.position.get(product, 0)
        desired_change = target_position - current_position
        desired_change = max(-10, min(10, desired_change))

        orders: List[Order] = []

        if desired_change > 0:
            remaining = min(desired_change, LIMIT - current_position)
            for ask_price in sorted(order_depth.sell_orders.keys()):
                if remaining <= 0:
                    break
                available = -order_depth.sell_orders[ask_price] if order_depth.sell_orders[ask_price] < 0 else order_depth.sell_orders[ask_price]
                buy_quantity = min(available, remaining)
                if buy_quantity > 0:
                    orders.append(Order(product, ask_price, buy_quantity))
                    remaining -= buy_quantity

        elif desired_change < 0:
            remaining = min(-desired_change, LIMIT + current_position)
            for bid_price in sorted(order_depth.buy_orders.keys(), reverse=True):
                if remaining <= 0:
                    break
                available = order_depth.buy_orders[bid_price] if order_depth.buy_orders[bid_price] > 0 else -order_depth.buy_orders[bid_price]
                sell_quantity = min(available, remaining)
                if sell_quantity > 0:
                    orders.append(Order(product, bid_price, -sell_quantity))
                    remaining -= sell_quantity

        result[product] = orders

    # ─── EXISTING: ML trade (OXYGEN_SHAKE_GARLIC) ────────────────────────

    def _ml_trade(
        self, data: Dict, sym: str, depth: OrderDepth, pos: int, bid: int, ask: int
    ) -> List[Order]:
        m = (bid + ask) / 2.0
        bidv = max(0, int(depth.buy_orders.get(bid, 0)))
        askv = max(0, -int(depth.sell_orders.get(ask, 0)))
        total = bidv + askv
        obi = (bidv - askv) / total if total > 0 else 0.0

        key = "ml_" + sym
        mids = data.get(key, [])
        mids.append(m)
        mids = mids[-11:]
        data[key] = mids
        if len(mids) < 11:
            return []

        cfg = ML_CONFIG[sym]
        vals = []
        for lag in (1, 2, 5, 10):
            vals.append(mids[-1] - mids[-1 - lag] if len(mids) > lag else 0.0)
        vals.extend([ask - bid, obi, bidv, askv])

        z = cfg["intercept"]
        for x, mu, scale, coef in zip(vals, cfg["mean"], cfg["scale"], cfg["coef"]):
            z += ((x - mu) / scale) * coef
        prob_up = 1.0 / (1.0 + math.exp(-z))

        threshold = cfg["q"]
        buy_px = bid + 1 if ask - bid > 1 else bid
        sell_px = ask - 1 if ask - bid > 1 else ask

        orders: List[Order] = []
        if prob_up > threshold:
            qty = max(0, LIMIT - pos)
            if qty > 0:
                orders.append(Order(sym, buy_px, qty))
        elif prob_up < 1.0 - threshold:
            qty = max(0, LIMIT + pos)
            if qty > 0:
                orders.append(Order(sym, sell_px, -qty))
        return orders

    # ─── EXISTING: Mean reversion (ROBOT_IRONING) ────────────────────────

    def _mean_reversion(
        self, data: Dict, sym: str, depth: OrderDepth, pos: int, bid: int, ask: int
    ) -> List[Order]:
        m = (bid + ask) / 2.0
        key = "mr_" + sym
        prev = data.get(key)
        data[key] = m
        if prev is None:
            return []

        last_ret = m - float(prev)
        if abs(last_ret) < 0.5:
            return []

        buy_px = bid + 1 if ask - bid > 1 else bid
        sell_px = ask - 1 if ask - bid > 1 else ask

        orders: List[Order] = []
        if last_ret > 0:
            qty = max(0, LIMIT + pos)
            if qty > 0:
                orders.append(Order(sym, sell_px, -qty))
        else:
            qty = max(0, LIMIT - pos)
            if qty > 0:
                orders.append(Order(sym, buy_px, qty))
        return orders

    # ─── EXISTING: EMA market making ─────────────────────────────────────

    def _ema_mm(
        self, data: Dict, sym: str, depth: OrderDepth, pos: int, bid: int, ask: int
    ) -> List[Order]:
        m = (bid + ask) / 2.0
        spread = ask - bid

        ema_key = "ef_" + sym
        prev_ema = data.get(ema_key)
        if prev_ema is None:
            ema = m
        else:
            ema = FAIR_ALPHA * m + (1.0 - FAIR_ALPHA) * float(prev_ema)
        data[ema_key] = ema

        hist_key = "eh_" + sym
        hist = data.get(hist_key, [])
        hist.append(m)
        if len(hist) > 30:
            hist = hist[-30:]
        data[hist_key] = hist

        reservation = ema - 0.5 * pos

        trend = 0.0
        if len(hist) >= 20:
            trend = hist[-1] - hist[0]

        orders: List[Order] = []

        if spread > 1:
            my_bid = bid + 1
            my_ask = ask - 1
        else:
            my_bid = bid
            my_ask = ask

        buy_size = LIMIT - pos
        sell_size = LIMIT + pos

        if pos >= 7:
            buy_size = min(buy_size, 1)
        elif pos >= 4:
            buy_size = min(buy_size, 3)

        if pos <= -7:
            sell_size = min(sell_size, 1)
        elif pos <= -4:
            sell_size = min(sell_size, 3)

        trend_threshold = max(3.0, spread * 2.0)
        suppress_buy = trend < -trend_threshold and pos >= 0
        suppress_sell = trend > trend_threshold and pos <= 0

        if buy_size > 0 and my_bid <= reservation and not suppress_buy:
            orders.append(Order(sym, int(my_bid), buy_size))
        if sell_size > 0 and my_ask >= reservation and not suppress_sell:
            orders.append(Order(sym, int(my_ask), -sell_size))

        if pos >= 6 and sell_size > 0:
            clear_px = int(m)
            if clear_px > bid:
                clear_qty = min(pos - 3, sell_size)
                if clear_qty > 0:
                    orders.append(Order(sym, clear_px, -clear_qty))
        elif pos <= -6 and buy_size > 0:
            clear_px = int(m)
            if clear_px < ask:
                clear_qty = min(-pos - 3, buy_size)
                if clear_qty > 0:
                    orders.append(Order(sym, clear_px, clear_qty))

        return orders

    # ─── EXISTING: Penny market making ───────────────────────────────────

    def _penny_mm(
        self, sym: str, depth: OrderDepth, pos: int, bid: int, ask: int
    ) -> List[Order]:
        orders: List[Order] = []
        spread = ask - bid

        if spread > 1:
            my_bid = bid + 1
            my_ask = ask - 1
        else:
            my_bid = bid
            my_ask = ask

        buy_size = LIMIT - pos
        sell_size = LIMIT + pos

        if buy_size > 0:
            orders.append(Order(sym, my_bid, buy_size))
        if sell_size > 0:
            orders.append(Order(sym, my_ask, -sell_size))

        return orders

    def _directional_mm(
        self, data: Dict, sym: str, depth: OrderDepth, pos: int, bid: int, ask: int
    ) -> List[Order]:
        """Microprice-based MM with directional target position and inventory skew."""
        cfg = DIRECTIONAL_MM_CFG[sym]
        spread = ask - bid
        if spread <= 0:
            return []

        # Microprice
        bid_v = depth.buy_orders.get(bid, 0)
        ask_v = -depth.sell_orders.get(ask, 0)
        total_v = bid_v + ask_v
        if total_v > 0:
            fair = (bid * ask_v + ask * bid_v) / total_v
        else:
            fair = (bid + ask) / 2.0

        # EWMA for mean-reversion overlay
        ewma_key = "dew_" + sym
        prev = data.get(ewma_key)
        EWMA_ALPHA = 0.93
        if prev is None:
            ewma_mid = fair
            ewma_var = 0.0
        else:
            ewma_mid = EWMA_ALPHA * prev[0] + (1 - EWMA_ALPHA) * fair
            ewma_var = EWMA_ALPHA * prev[1] + (1 - EWMA_ALPHA) * (fair - ewma_mid) ** 2
        data[ewma_key] = [ewma_mid, ewma_var]

        # Mean-reversion adjustment
        base_target = cfg["target_pos"]
        MR_K = 1.5
        MR_CAP = 8
        if ewma_var > 4.0:
            z = (fair - ewma_mid) / math.sqrt(ewma_var)
            mr_adj = max(-MR_CAP, min(MR_CAP, -MR_K * z))
        else:
            mr_adj = 0.0

        target_pos = max(-LIMIT, min(LIMIT, base_target + mr_adj))

        # Inventory skew anchored at dynamic target
        deviation = pos - target_pos
        inv_shift = cfg["inv_skew"] * deviation / LIMIT
        skewed_fair = fair - inv_shift

        half = max(cfg["min_half"], spread / 4.0)
        our_bid_px = math.floor(skewed_fair - half)
        our_ask_px = math.ceil(skewed_fair + half)

        if our_ask_px <= our_bid_px:
            our_ask_px = our_bid_px + 1

        buy_capacity = LIMIT - pos
        sell_capacity = LIMIT + pos
        buy_qty = min(cfg["size"], max(0, buy_capacity))
        sell_qty = min(cfg["size"], max(0, sell_capacity))

        orders: List[Order] = []

        # Take the cross if book is inside our fair
        ask_take_qty = 0
        if bid_v > 0 and ask <= skewed_fair - half and buy_qty > 0:
            ask_take_qty = min(ask_v, buy_qty)
            if ask_take_qty > 0:
                orders.append(Order(sym, ask, ask_take_qty))

        bid_take_qty = 0
        if ask_v > 0 and bid >= skewed_fair + half and sell_qty > 0:
            bid_take_qty = min(bid_v, sell_qty)
            if bid_take_qty > 0:
                orders.append(Order(sym, bid, -bid_take_qty))

        # Passive quotes
        quote_buy = max(0, buy_qty - ask_take_qty)
        quote_sell = max(0, sell_qty - bid_take_qty)

        if quote_buy > 0:
            orders.append(Order(sym, our_bid_px, quote_buy))
        if quote_sell > 0:
            orders.append(Order(sym, our_ask_px, -quote_sell))

        return orders
