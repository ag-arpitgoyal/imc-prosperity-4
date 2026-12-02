# Base: a_test2 for VFE, HGP, and near-ATM options
# Swap: a_test3 z-take for VEV_4000, VEV_5300
#
# Delta hedging still reads positions from all products — works regardless
# of which strategy generated them.
# ============================================================================

from __future__ import annotations
import math
import json
from typing import Any
from datamodel import (
    Order, OrderDepth, TradingState, ProsperityEncoder,
    Symbol, Listing, Trade, Observation,
)


# ============================================================================
# Logger (for IMC Prosperity visualizer)
# ============================================================================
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


# ============================================================================
# Products and limits
# ============================================================================
UNDERLYING = "VELVETFRUIT_EXTRACT"
HYDROGEL = "HYDROGEL_PACK"
OPTION_STRIKES = {
    "VEV_4000": 4000, "VEV_4500": 4500, "VEV_5000": 5000, "VEV_5100": 5100,
    "VEV_5200": 5200, "VEV_5300": 5300, "VEV_5400": 5400, "VEV_5500": 5500,
}
POSITION_LIMITS = {UNDERLYING: 200, HYDROGEL: 200}
for _p in [*OPTION_STRIKES, "VEV_6000", "VEV_6500"]:
    POSITION_LIMITS[_p] = 300

# Options handled by a_test2's BS market maker (near-ATM where BS shines)
BS_OPTIONS = {"VEV_5000", "VEV_5100", "VEV_5200", "VEV_5400", "VEV_5500"}

# Options handled by a_test3's z-take (deep ITM + far OTM where simple MR wins)
ZTAKE_OPTION_CFGS = [
    {"symbol": "VEV_4000", "mean": 1247, "sd": 17.114, "z_thresh": 1.5, "take_size": 10, "limit": 300, "prior": 10**9},
    {"symbol": "VEV_5300", "mean":   43, "sd":  8.976, "z_thresh": 0.5, "take_size": 10, "limit": 300, "prior":   200},
]

# VEV_4500 uses a_test2's DeepITMStrategy (structural fair + inventory skew)
DEEP_ITM_PRODUCTS = [4500]

# ============================================================================
# Model parameters
# ============================================================================
FINAL_TIMESTAMP = 1_000_000.0
UNDERLYING_MU = 5250.0
HYDROGEL_MU = 10000.0
UNDERLYING_KAPPA = 12.0
OPTION_KAPPA = 12.0

# Edges
UNDERLYING_EDGE = 12.0
HYDROGEL_EDGE = 12.0
OPTION_EDGE = 9.5
HIGH_GAMMA_EDGE = 1.0
PASSIVE_OPTION_EDGE = 1.0
PASSIVE_VFE_BID_EDGE = 10
PASSIVE_VFE_ASK_EDGE = 5
PASSIVE_HGP_BID_EDGE = 1
PASSIVE_HGP_ASK_EDGE = 12
PASSIVE_SIZE = 10
OPTION_POSITION_PENALTY = 1.0
DELTA_HEDGE_BETA = 0.02
HIGH_GAMMA_OPTIONS = {"VEV_5300", "VEV_5400", "VEV_5500"}

# Mark 67 / Mark 49 informed-flow suppression on VVF
M67_BUYER = "Mark 67"
M49_SELLER = "Mark 49"
SIGNAL_WINDOW = 20 * 100  # 20 updates of 100ts each

# ============================================================================
# V9: Conditional IV sampling for vol regime detection
# ============================================================================
IV_SOURCE = "VEV_5300"
IV_STRIKE = 5300
SPOT_NEAR_MEAN_THRESHOLD = 10.0   # only sample IV when |spot - 5250| < this
N_SAMPLES_TO_LOCK = 50            # need this many good samples before locking
VOL_FLOOR = 130.0                 # never lock below this
VOL_CAP = 170.0                   # never lock above this
OVERRIDE_THRESHOLD = 160.0        # if median < this, DON'T lock (low-vol regime)
OPTION_VOL_DEFAULT = 130.0        # default vol when not locked

# ============================================================================
# V10: Deep ITM module for VEV_4500
# ============================================================================
ITM_STRIKES = (4000, 4500)
ITM_STRUCTURAL_FV = {k: UNDERLYING_MU - k for k in ITM_STRIKES}  # {4000:1250, 4500:750}
ITM_TAKE_EDGE = 1
ITM_INV_SCALE = 18
ITM_PASSIVE_CAP = 150
ITM_PASSIVE_CLIP = 50
ITM_DELTA_WEIGHT = 0.5

# ============================================================================
# V11: Hydrogel micro-take (asymmetric, exploits upward drift)
# ============================================================================
MICRO_HGP_BUY_EDGE = 6      # (de-risked from 4)
MICRO_HGP_SELL_EDGE = None   # None = keep default HYDROGEL_EDGE for sells

# ============================================================================
# V53: Mark 22 vulnerable-strike mask (asymmetric buy edge)
# ============================================================================
# Mark 22 is a heavy OTM seller pressing market prices below theoretical fair.
# We buy aggressively at the strikes where this pressure shows up most.
# Validated mask: {VEV_5200, VEV_5500}. VEV_5400 was tested and HURT R4 by $10K
# when included (HIGH_GAMMA_EDGE=1.0 means reducing further triggers
# adversely-selected fills). VEV_6000/6500 are dead markets, no effect.
# Reduction tuned to 1.5 (their V12 used 2.5, we measured 1.5 wins by ~$900).
# Leash mechanism (V12's 0.25x delta weight on vulnerable strikes) was tested
# and does not add value in our backtester, so omitted.
MARK22_VULNERABLE_STRIKES = {"VEV_5200", "VEV_5500"}
OPTION_BUY_EDGE_REDUCTION = 1.5
OPTION_BUY_EDGE_FLOOR = 0.5


# ============================================================================
# Math helpers
# ============================================================================
def normal_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

def normal_pdf(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)

def time_left(ts):
    return max(0.0, (FINAL_TIMESTAMP - float(ts)) / FINAL_TIMESTAMP)

def ou_terminal_mean(spot, mean, kappa, ts):
    return mean + (spot - mean) * math.exp(-kappa * time_left(ts))


def call_fair_with_vol(spot, strike, ts, vol):
    tau = time_left(ts)
    rho = math.exp(-OPTION_KAPPA * tau)
    tm = UNDERLYING_MU + (spot - UNDERLYING_MU) * rho
    tsd = vol * math.sqrt(max(0.0, 1.0 - rho * rho))
    if tsd < 1e-9:
        return max(tm - strike, 0.0)
    d = (tm - strike) / tsd
    return (tm - strike) * normal_cdf(d) + tsd * normal_pdf(d)


def call_delta_with_vol(spot, strike, ts, vol):
    tau = time_left(ts)
    rho = math.exp(-OPTION_KAPPA * tau)
    tm = UNDERLYING_MU + (spot - UNDERLYING_MU) * rho
    tsd = vol * math.sqrt(max(0.0, 1.0 - rho * rho))
    if tsd < 1e-9:
        return rho if tm > strike else 0.0
    d = (tm - strike) / tsd
    return rho * normal_cdf(d)


def implied_vol_bisect(market_price, spot, strike, ts, lo=80.0, hi=250.0):
    intrinsic = max(spot - strike, 0.0)
    if market_price <= intrinsic + 0.5:
        return None
    if call_fair_with_vol(spot, strike, ts, hi) < market_price:
        return hi
    if call_fair_with_vol(spot, strike, ts, lo) > market_price:
        return lo
    for _ in range(35):
        mid = (lo + hi) / 2.0
        if call_fair_with_vol(spot, strike, ts, mid) < market_price:
            lo = mid
        else:
            hi = mid
        if hi - lo < 0.1:
            break
    return (lo + hi) / 2.0


# ============================================================================
# Order book helpers (shared across strategies)
# ============================================================================
def best_mid(d):
    if d is None or not d.buy_orders or not d.sell_orders:
        return None
    return (max(d.buy_orders) + min(d.sell_orders)) / 2.0


def sell_available(p, d, minp, cap):
    """Aggregate-sell against bids >= minp, posting at the BEST bid as price."""
    q, op = 0, None
    for pr in sorted(d.buy_orders, reverse=True):
        if pr < minp or q >= cap:
            break
        t = min(d.buy_orders[pr], cap - q)
        if t > 0:
            q += t
            op = pr
    if q <= 0 or op is None:
        return None
    return Order(p, int(op), -int(q))


def buy_available(p, d, maxp, cap):
    """Aggregate-buy against asks <= maxp, posting at the BEST ask as price."""
    q, op = 0, None
    for pr in sorted(d.sell_orders):
        if pr > maxp or q >= cap:
            break
        t = min(-d.sell_orders[pr], cap - q)
        if t > 0:
            q += t
            op = pr
    if q <= 0 or op is None:
        return None
    return Order(p, int(op), int(q))


def add_passive_quotes_split(p, d, fair, pos, lim, bid_edge, ask_edge,
                              orders, suppress_sell=False):
    """Post passive quotes 1 inside best bid/ask, with separate bid/ask edges."""
    if not d.buy_orders or not d.sell_orders:
        return pos
    bb = max(d.buy_orders)
    ba = min(d.sell_orders)
    bp = bb + 1
    if bp < ba and bp <= fair - bid_edge:
        q = min(PASSIVE_SIZE, max(0, lim - pos))
        if q > 0:
            orders.append(Order(p, int(bp), int(q)))
            pos += q
    if not suppress_sell:
        sp = ba - 1
        if sp > bb and sp >= fair + ask_edge:
            q = min(PASSIVE_SIZE, max(0, lim + pos))
            if q > 0:
                orders.append(Order(p, int(sp), -int(q)))
                pos -= q
    return pos


def add_passive_quotes(p, d, fair, pos, lim, edge, orders):
    return add_passive_quotes_split(p, d, fair, pos, lim, edge, edge, orders)


def delta_exposure(state, spot, vol):
    """Portfolio delta with half-weight on deep ITM strikes."""
    e = float(state.position.get(UNDERLYING, 0))
    for p, k in OPTION_STRIKES.items():
        delta = call_delta_with_vol(spot, k, state.timestamp, vol)
        weight = ITM_DELTA_WEIGHT if k in ITM_STRIKES else 1.0
        e += weight * state.position.get(p, 0) * delta
    return e


# ============================================================================
# Book walker (from a_test3) — fill against resting book on `side` at prices
# matching `ok(px)`, up to qty_target. side=+1 hits asks; side=-1 hits bids.
# ============================================================================
def walk_book(depth, side, sym, ok, qty_target):
    if side > 0:
        prices = sorted(depth.sell_orders)
        book = depth.sell_orders
    else:
        prices = sorted(depth.buy_orders, reverse=True)
        book = depth.buy_orders
    out, filled = [], 0
    for px in prices:
        if filled >= qty_target or not ok(px):
            break
        qty = min(abs(book[px]), qty_target - filled)
        if qty <= 0:
            break
        out.append(Order(sym, px, side * qty))
        filled += qty
    return out, filled


# ============================================================================
# V9: Conditional IV regime detection
# ============================================================================
class VolRegimeDetector:
    """Sample IV only when spot is near mean. After N samples, lock vol
    IF median > OVERRIDE_THRESHOLD (high-vol regime). Otherwise stay at default."""

    def update(self, state, ss, spot):
        if ss.get("vol_locked", False):
            return ss, ss["vol"]
        if spot is None or abs(spot - UNDERLYING_MU) >= SPOT_NEAR_MEAN_THRESHOLD:
            return ss, OPTION_VOL_DEFAULT
        depth = state.order_depths.get(IV_SOURCE)
        opt_mid = best_mid(depth) if depth else None
        if opt_mid is None:
            return ss, OPTION_VOL_DEFAULT
        iv = implied_vol_bisect(opt_mid, spot, IV_STRIKE, state.timestamp)
        if iv is None:
            return ss, OPTION_VOL_DEFAULT
        samples = ss.get("iv_samples", [])
        samples.append(iv)
        ss["iv_samples"] = samples
        if len(samples) >= N_SAMPLES_TO_LOCK:
            sorted_s = sorted(samples)
            median = sorted_s[len(sorted_s) // 2]
            # OVERRIDE: low-vol regime detected, don't lock - stay at default
            if median < OVERRIDE_THRESHOLD:
                ss["vol_locked"] = False
                ss["iv_samples"] = []
                return ss, OPTION_VOL_DEFAULT
            # High-vol regime: lock at median, capped/floored
            locked = max(VOL_FLOOR, min(VOL_CAP, median))
            ss["vol"] = locked
            ss["vol_locked"] = True
            ss["iv_samples"] = []
            return ss, locked
        return ss, OPTION_VOL_DEFAULT


# ============================================================================
# M67/M49 informed-flow suppression
# ============================================================================
class InformedFlowDetector:
    """Detects M67/M49 informed-flow trades on VFE and suppresses sells."""

    def update(self, state, ss):
        last_ts = ss.get("last_signal_ts", -10**9)
        for t in state.market_trades.get(UNDERLYING, []):
            if t.buyer == M67_BUYER or t.seller == M49_SELLER:
                if t.timestamp > last_ts:
                    last_ts = t.timestamp
        ss["last_signal_ts"] = last_ts
        return ss

    def is_active(self, state, ss):
        last_ts = ss.get("last_signal_ts", -10**9)
        return (state.timestamp - last_ts) <= SIGNAL_WINDOW and last_ts >= 0


# ============================================================================
# V1/V11: OU mean-reversion strategy (VFE + HGP)
# ============================================================================
class OUMeanReversionStrategy:
    """OU mean-reversion trade with optional asymmetric take edges.
    Used for VELVETFRUIT_EXTRACT and HYDROGEL_PACK."""

    def trade(self, p, d, pos, mean, edge, bid_pe, ask_pe, ts, fs=0.0,
              suppress_sell=False, take_buy_edge=None, take_sell_edge=None):
        """take_buy_edge/take_sell_edge override the default `edge` for active takes."""
        spot = best_mid(d)
        if spot is None:
            return []
        lim = POSITION_LIMITS[p]
        fair = ou_terminal_mean(spot, mean, UNDERLYING_KAPPA, ts) + fs
        sell_edge = take_sell_edge if take_sell_edge is not None else edge
        buy_edge  = take_buy_edge  if take_buy_edge  is not None else edge
        orders = []
        if not suppress_sell:
            sc = lim + pos
            if sc > 0:
                o = sell_available(p, d, fair + sell_edge, sc)
                if o is not None:
                    orders.append(o)
                    pos += o.quantity
        bc = lim - pos
        if bc > 0:
            o = buy_available(p, d, fair - buy_edge, bc)
            if o is not None:
                orders.append(o)
                pos += o.quantity
        add_passive_quotes_split(p, d, fair, pos, lim, bid_pe, ask_pe, orders,
                                  suppress_sell=suppress_sell)
        logger.print(f"{p} spot={spot:.0f} fair={fair:.1f} pos={pos} be={buy_edge} se={sell_edge} #ord={len(orders)}")
        return orders


# ============================================================================
# V1/V53: Generic option market maker (near-ATM options)
# ============================================================================
class OptionMarketMaker:
    """Option market making with BS fair value, inventory penalty,
    and V53 Mark 22 asymmetric buy edge on vulnerable strikes."""

    @staticmethod
    def _option_edge(p):
        return HIGH_GAMMA_EDGE if p in HIGH_GAMMA_OPTIONS else OPTION_EDGE

    def trade(self, p, d, pos, spot, ts, vol):
        lim = POSITION_LIMITS[p]
        fair = call_fair_with_vol(spot, OPTION_STRIKES[p], ts, vol)
        fair -= OPTION_POSITION_PENALTY * pos / lim
        sell_edge = self._option_edge(p)
        # V53: asymmetric buy edge on Mark 22 vulnerable strikes only
        if p in MARK22_VULNERABLE_STRIKES:
            buy_edge = max(OPTION_BUY_EDGE_FLOOR,
                           sell_edge - OPTION_BUY_EDGE_REDUCTION)
        else:
            buy_edge = sell_edge
        orders = []
        if spot >= UNDERLYING_MU:
            sc = lim + pos
            if sc > 0:
                o = sell_available(p, d, fair + sell_edge, sc)
                if o is not None:
                    orders.append(o)
                    pos += o.quantity
        bc = lim - pos
        if bc > 0:
            o = buy_available(p, d, fair - buy_edge, bc)
            if o is not None:
                orders.append(o)
                pos += o.quantity
        add_passive_quotes(p, d, fair, pos, lim, PASSIVE_OPTION_EDGE, orders)
        logger.print(f"{p} fair={fair:.1f} vol={vol:.1f} pos={pos} be={buy_edge:.1f} se={sell_edge:.1f} #ord={len(orders)}")
        return orders


# ============================================================================
# V10: Deep ITM module for VEV_4500
# ============================================================================
class DeepITMStrategy:
    """Specialized deep-ITM logic with structural fair, inventory skew,
    aggressive passive market making."""

    def trade(self, sym, depth, pos, strike,
              take_edge=ITM_TAKE_EDGE, scale=ITM_INV_SCALE,
              passive_cap=ITM_PASSIVE_CAP, passive_clip=ITM_PASSIVE_CLIP):
        if depth is None or not depth.buy_orders or not depth.sell_orders:
            return []
        fair = ITM_STRUCTURAL_FV[strike]
        limit = POSITION_LIMITS[sym]
        inv_offset = int(abs(pos) / limit * scale)

        # Inventory-skewed thresholds
        if pos < 0:
            buy_thresh = fair - take_edge - inv_offset
            sell_thresh = fair + take_edge
        elif pos > 0:
            buy_thresh = fair - take_edge
            sell_thresh = fair + take_edge + inv_offset
        else:
            buy_thresh = fair - take_edge
            sell_thresh = fair + take_edge

        orders = []

        logger.print(f"{sym} fair={fair} pos={pos} inv_off={inv_offset} bt={buy_thresh} st={sell_thresh}")

        # Active sell: sweep bids >= sell_thresh, post at best bid
        sc = limit + pos
        if sc > 0 and max(depth.buy_orders) >= sell_thresh:
            q = 0
            for pr in sorted(depth.buy_orders, reverse=True):
                if pr < sell_thresh or q >= sc:
                    break
                q += min(depth.buy_orders[pr], sc - q)
            if q > 0:
                orders.append(Order(sym, int(max(depth.buy_orders)), -int(q)))
                pos -= q

        # Active buy: sweep asks <= buy_thresh, post at best ask
        bc = limit - pos
        if bc > 0 and min(depth.sell_orders) <= buy_thresh:
            q = 0
            for pr in sorted(depth.sell_orders):
                if pr > buy_thresh or q >= bc:
                    break
                q += min(-depth.sell_orders[pr], bc - q)
            if q > 0:
                orders.append(Order(sym, int(min(depth.sell_orders)), int(q)))
                pos += q

        # Passive market making (only when not too inventory-saturated)
        if abs(pos) < passive_cap:
            bb = max(depth.buy_orders)
            ba = min(depth.sell_orders)
            spread = ba - bb
            edge = max(1, spread // 2)
            buy_quote = int(round(fair - edge))
            sell_quote = int(round(fair + edge))
            if buy_quote <= bb:
                buy_quote = bb + 1
            if sell_quote >= ba:
                sell_quote = ba - 1
            if buy_quote < ba:
                q = min(passive_clip, max(0, limit - pos))
                if q > 0:
                    orders.append(Order(sym, buy_quote, int(q)))
            if sell_quote > bb:
                q = min(passive_clip, max(0, limit + pos))
                if q > 0:
                    orders.append(Order(sym, sell_quote, -int(q)))

        return orders


# ============================================================================
# Z-take strategy (from a_test3) — for VEV_4000, VEV_5300
# ============================================================================
class ZTakeStrategy:
    """Bayesian-blended z-score mean-reversion taker.
    Effective mean = (prior * static_mean + sum_obs) / (prior + n_obs).
    Crosses the spread when |z| >= z_thresh; sits out otherwise."""

    def trade(self, state, cfg, store):
        sym = cfg["symbol"]
        depth = state.order_depths.get(sym)
        if not depth or not depth.buy_orders or not depth.sell_orders:
            return []
        mid = (max(depth.buy_orders) + min(depth.sell_orders)) / 2.0

        zt = store.setdefault("_zt", {})
        s = zt.setdefault(sym, [0, 0.0])
        s[0] += 1
        s[1] += mid
        n, total = s

        static_mean = float(cfg["mean"])
        sd = float(cfg["sd"])
        if sd <= 0:
            return []
        prior = cfg["prior"]
        eff_mean = (prior * static_mean + total) / (prior + n)
        z = (mid - eff_mean) / sd
        if abs(z) < cfg["z_thresh"]:
            return []

        pos = state.position.get(sym, 0)
        limit = cfg["limit"]
        take_size = cfg["take_size"]

        if z > 0:
            room = max(0, min(take_size, limit + pos))
            if room <= 0:
                return []
            orders, _ = walk_book(depth, -1, sym, lambda px: px >= eff_mean, room)
            logger.print(f"{sym} zt z={z:.2f} mean={eff_mean:.1f} pos={pos} SELL #ord={len(orders)}")
            return orders

        room = max(0, min(take_size, limit - pos))
        if room <= 0:
            return []
        orders, _ = walk_book(depth, +1, sym, lambda px: px <= eff_mean, room)
        logger.print(f"{sym} zt z={z:.2f} mean={eff_mean:.1f} pos={pos} BUY #ord={len(orders)}")
        return orders


# ============================================================================
# Trader (orchestrator)
# ============================================================================
class Trader:

    def __init__(self):
        self.vol_detector = VolRegimeDetector()
        self.signal_detector = InformedFlowDetector()
        self.ou_strategy = OUMeanReversionStrategy()
        self.option_mm = OptionMarketMaker()
        self.itm_strategy = DeepITMStrategy()
        self.ztake = ZTakeStrategy()

    def run(self, state):
        try:
            ss = json.loads(state.traderData) if state.traderData else {}
        except Exception:
            ss = {}
        ss = self.signal_detector.update(state, ss)

        result = {}
        vvf_depth = state.order_depths.get(UNDERLYING)
        vvf_spot = best_mid(vvf_depth)

        # V9: get current vol (locked or default)
        ss, cur_vol = self.vol_detector.update(state, ss, vvf_spot)

        signal_active = self.signal_detector.is_active(state, ss)

        logger.print(f"t={state.timestamp} spot={vvf_spot} vol={cur_vol:.1f} locked={ss.get('vol_locked', False)} sig_active={signal_active}")

        # --- VVF (with M67 sells-suppression) ---
        if UNDERLYING in state.order_depths:
            fs = 0.0
            if vvf_spot is not None:
                delta_exp = delta_exposure(state, vvf_spot, cur_vol)
                fs = -DELTA_HEDGE_BETA * delta_exp
                logger.print(f"VFE delta_exp={delta_exp:.1f} fs={fs:.2f}")
            position = state.position.get(UNDERLYING, 0)
            orders = self.ou_strategy.trade(
                UNDERLYING, state.order_depths[UNDERLYING], position,
                UNDERLYING_MU, UNDERLYING_EDGE,
                PASSIVE_VFE_BID_EDGE, PASSIVE_VFE_ASK_EDGE,
                state.timestamp, fs,
                suppress_sell=signal_active,
            )
            if orders:
                result[UNDERLYING] = orders

        # --- Hydrogel (V11: micro-buy at edge=6, sell at default 12) ---
        if HYDROGEL in state.order_depths:
            position = state.position.get(HYDROGEL, 0)
            orders = self.ou_strategy.trade(
                HYDROGEL, state.order_depths[HYDROGEL], position,
                HYDROGEL_MU, HYDROGEL_EDGE,
                PASSIVE_HGP_BID_EDGE, PASSIVE_HGP_ASK_EDGE,
                state.timestamp,
                take_buy_edge=MICRO_HGP_BUY_EDGE,
                take_sell_edge=MICRO_HGP_SELL_EDGE,
            )
            if orders:
                result[HYDROGEL] = orders

        # --- Near-ATM options: BS market maker (VEV_5000/5100/5200/5400/5500) ---
        if vvf_spot is not None:
            for product in BS_OPTIONS:
                depth = state.order_depths.get(product)
                if depth is None:
                    continue
                position = state.position.get(product, 0)
                orders = self.option_mm.trade(product, depth, position, vvf_spot,
                                              state.timestamp, cur_vol)
                if orders:
                    result[product] = orders

        # --- Deep ITM + far OTM: z-take (VEV_4000/5300) ---
        for cfg in ZTAKE_OPTION_CFGS:
            orders = self.ztake.trade(state, cfg, ss)
            if orders:
                result[cfg["symbol"]] = orders

        # --- VEV_4500: DeepITMStrategy (structural fair + inventory skew) ---
        for strike in DEEP_ITM_PRODUCTS:
            sym = f"VEV_{strike}"
            depth = state.order_depths.get(sym)
            if depth is None:
                continue
            position = state.position.get(sym, 0)
            orders = self.itm_strategy.trade(sym, depth, position, strike)
            if orders:
                result[sym] = orders

        trader_data = json.dumps(ss)
        logger.flush(state, result, 0, trader_data)
        return result, 0, trader_data
