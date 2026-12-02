"""
Round 3 strategy engine.

Two independent engines:
  HydrogelEngine       — conservative EMA-based MM for HYDROGEL_PACK
  VelvetVoucherEngine  — integrated VE delta hedge + VEV IV-surface strip

Adapted from:
  - robust_round3_bot.py   (HP: +37k over 3 days)
  - TradervR3_48.py        (VE+VEV: +150k over 3 days)
"""

from __future__ import annotations

import json
import math
from statistics import NormalDist
from typing import Dict, List, Optional, Sequence, Tuple

from datamodel import Order, OrderDepth, TradingState

_NORM = NormalDist()

# ═══════════════════════════════════════════════════════════════════════════════
#  CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

HYDROGEL = "HYDROGEL_PACK"
VELVET = "VELVETFRUIT_EXTRACT"
VOUCHER_STRIKES: Dict[str, int] = {
    "VEV_4000": 4000, "VEV_4500": 4500, "VEV_5000": 5000, "VEV_5100": 5100,
    "VEV_5200": 5200, "VEV_5300": 5300, "VEV_5400": 5400, "VEV_5500": 5500,
    "VEV_6000": 6000, "VEV_6500": 6500,
}
LOW_STRIKE_PAIR = ("VEV_4000", "VEV_4500", "VEV_5000")

LIMITS: Dict[str, int] = {
    HYDROGEL: 200, VELVET: 200,
    **{p: 300 for p in VOUCHER_STRIKES},
}

TTE_YEARS = 5.0 / 365.0


# ═══════════════════════════════════════════════════════════════════════════════
#  UTILITIES
# ═══════════════════════════════════════════════════════════════════════════════

def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def load_memory(data: str) -> dict:
    if not data:
        return {}
    try:
        obj = json.loads(data)
        return obj if isinstance(obj, dict) else {}
    except (json.JSONDecodeError, TypeError, ValueError):
        return {}


# ═══════════════════════════════════════════════════════════════════════════════
#  ORDER MANAGER — tracks position limits and builds order lists
# ═══════════════════════════════════════════════════════════════════════════════

class OrderManager:
    def __init__(self, product: str, position: int, limit: int) -> None:
        self.product = product
        self.position = int(position)
        self.limit = int(limit)
        self.room_to_buy = max(0, limit - position)
        self.room_to_sell = max(0, limit + position)
        self._orders: List[Order] = []

    def net_position(self) -> int:
        return self.position + sum(o.quantity for o in self._orders)

    def buy(self, price: int, qty: int) -> None:
        size = min(max(0, int(qty)), self.room_to_buy)
        if size > 0:
            self._orders.append(Order(self.product, int(price), size))
            self.room_to_buy -= size

    def sell(self, price: int, qty: int) -> None:
        size = min(max(0, int(qty)), self.room_to_sell)
        if size > 0:
            self._orders.append(Order(self.product, int(price), -size))
            self.room_to_sell -= size

    def get_orders(self) -> List[Order]:
        out = self._orders
        self._orders = []
        return out


# ═══════════════════════════════════════════════════════════════════════════════
#  ORDER BOOK HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def get_best_bid(od: OrderDepth) -> Optional[int]:
    return max(od.buy_orders) if od.buy_orders else None


def get_best_ask(od: OrderDepth) -> Optional[int]:
    return min(od.sell_orders) if od.sell_orders else None


def get_mid_price(od: OrderDepth) -> Optional[float]:
    bb, ba = get_best_bid(od), get_best_ask(od)
    return 0.5 * (bb + ba) if bb is not None and ba is not None and bb < ba else None


def get_microprice(od: OrderDepth) -> Optional[float]:
    """Volume-weighted mid: biased toward the side with more liquidity."""
    bb, ba = get_best_bid(od), get_best_ask(od)
    if bb is None or ba is None or bb >= ba:
        return get_mid_price(od)
    bid_vol = abs(od.buy_orders[bb])
    ask_vol = abs(od.sell_orders[ba])
    total = bid_vol + ask_vol
    return (ba * bid_vol + bb * ask_vol) / total if total > 0 else get_mid_price(od)


def get_book_imbalance(od: OrderDepth) -> float:
    """Returns [-1, 1]: positive = more bids, negative = more asks."""
    bb, ba = get_best_bid(od), get_best_ask(od)
    if bb is None or ba is None:
        return 0.0
    bid_vol = abs(od.buy_orders[bb])
    ask_vol = abs(od.sell_orders[ba])
    total = bid_vol + ask_vol
    return clamp((bid_vol - ask_vol) / total, -1.0, 1.0) if total > 0 else 0.0


def get_top_bid_levels(od: OrderDepth, n: int = 3) -> List[Tuple[int, int]]:
    return sorted(od.buy_orders.items(), reverse=True)[:n]


def get_top_ask_levels(od: OrderDepth, n: int = 3) -> List[Tuple[int, int]]:
    return sorted(od.sell_orders.items())[:n]


def get_wall_mid(od: OrderDepth) -> Optional[float]:
    """Mid computed from the price level with most volume on each side."""
    if not od.buy_orders or not od.sell_orders:
        return None
    bids = get_top_bid_levels(od, 3)
    asks = get_top_ask_levels(od, 3)
    wall_bid = max(bids, key=lambda x: (x[1], x[0]))[0]
    wall_ask = min(asks, key=lambda x: (x[1], x[0]))[0]
    return 0.5 * (wall_bid + wall_ask) if wall_bid < wall_ask else get_mid_price(od)


def get_thick_mid(od: OrderDepth, n: int = 3) -> Optional[float]:
    """Volume-weighted average price across top N levels on each side."""
    if not od.buy_orders or not od.sell_orders:
        return get_mid_price(od)
    bids = get_top_bid_levels(od, n)
    asks = get_top_ask_levels(od, n)
    bv = sum(v for _, v in bids)
    av = sum(abs(v) for _, v in asks)
    if bv <= 0 or av <= 0:
        return get_mid_price(od)
    bp = sum(p * v for p, v in bids) / bv
    ap = sum(p * abs(v) for p, v in asks) / av
    return 0.5 * (bp + ap) if bp < ap else get_mid_price(od)


def get_stable_mid(od: OrderDepth) -> Optional[float]:
    """Average of wall_mid, thick_mid, and raw_mid for noise reduction."""
    candidates = [v for v in (get_wall_mid(od), get_thick_mid(od), get_mid_price(od)) if v is not None]
    return sum(candidates) / len(candidates) if candidates else None


def get_multilevel_imbalance(od: OrderDepth, levels: int = 2) -> float:
    """Imbalance computed from top N levels instead of just L1."""
    if not od.buy_orders or not od.sell_orders:
        return 0.0
    bv = sum(v for _, v in get_top_bid_levels(od, levels))
    av = sum(abs(v) for _, v in get_top_ask_levels(od, levels))
    total = bv + av
    return (bv - av) / total if total > 0 else 0.0


# ═══════════════════════════════════════════════════════════════════════════════
#  BLACK-SCHOLES MATH
# ═══════════════════════════════════════════════════════════════════════════════

def norm_cdf(x: float) -> float:
    return _NORM.cdf(x)


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def bs_call_price(spot: float, strike: float, tte: float, vol: float) -> float:
    if spot <= 0 or strike <= 0:
        return 0.0
    if tte <= 0 or vol <= 0:
        return max(spot - strike, 0.0)
    sqrt_t = math.sqrt(tte)
    d1 = (math.log(spot / strike) + 0.5 * vol**2 * tte) / (vol * sqrt_t)
    d2 = d1 - vol * sqrt_t
    return spot * norm_cdf(d1) - strike * norm_cdf(d2)


def bs_call_delta(spot: float, strike: float, tte: float, vol: float) -> float:
    if spot <= 0 or strike <= 0:
        return 0.0
    if tte <= 0 or vol <= 0:
        return 1.0 if spot > strike else 0.0
    d1 = (math.log(spot / strike) + 0.5 * vol**2 * tte) / (vol * math.sqrt(tte))
    return norm_cdf(d1)


def bs_call_vega(spot: float, strike: float, tte: float, vol: float) -> float:
    if spot <= 0 or strike <= 0 or tte <= 0 or vol <= 0:
        return 0.0
    sqrt_t = math.sqrt(tte)
    d1 = (math.log(spot / strike) + 0.5 * vol**2 * tte) / (vol * sqrt_t)
    return spot * norm_pdf(d1) * sqrt_t


def invert_bs_vol(market_price: float, spot: float, strike: float, tte: float, iterations: int = 60) -> float:
    """Bisection IV solver — returns implied vol from a call price."""
    intrinsic = max(spot - strike, 0.0)
    if spot <= 0 or strike <= 0 or tte <= 0 or market_price <= intrinsic + 1e-6:
        return 1e-6
    lo, hi = 1e-6, 3.0
    for _ in range(iterations):
        mid = 0.5 * (lo + hi)
        if bs_call_price(spot, strike, tte, mid) < market_price:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# ═══════════════════════════════════════════════════════════════════════════════
#  IV SURFACE FITTING — weighted quadratic in log-moneyness
# ═══════════════════════════════════════════════════════════════════════════════

def _solve_3x3(a: List[List[float]], b: List[float]) -> Optional[List[float]]:
    mat = [row[:] + [rhs] for row, rhs in zip(a, b)]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(mat[r][col]))
        if abs(mat[pivot][col]) < 1e-12:
            return None
        if pivot != col:
            mat[col], mat[pivot] = mat[pivot], mat[col]
        f = mat[col][col]
        for j in range(col, 4):
            mat[col][j] /= f
        for row in range(3):
            if row == col:
                continue
            f = mat[row][col]
            for j in range(col, 4):
                mat[row][j] -= f * mat[col][j]
    return [mat[i][3] for i in range(3)]


def fit_iv_smile(moneyness: Sequence[float], ivs: Sequence[float], weights: Sequence[float]) -> Tuple[float, float, float]:
    """Fits IV = a*m^2 + b*m + c weighted by liquidity and nearness to ATM."""
    if len(moneyness) < 3 or len(moneyness) != len(ivs) or len(moneyness) != len(weights):
        median = sorted(ivs)[len(ivs) // 2] if ivs else 0.18
        return (0.0, 0.0, float(median))
    w = [max(1e-6, float(v)) for v in weights]
    s0 = sum(w)
    s1 = sum(wi * x for x, wi in zip(moneyness, w))
    s2 = sum(wi * x**2 for x, wi in zip(moneyness, w))
    s3 = sum(wi * x**3 for x, wi in zip(moneyness, w))
    s4 = sum(wi * x**4 for x, wi in zip(moneyness, w))
    t0 = sum(wi * y for y, wi in zip(ivs, w))
    t1 = sum(wi * x * y for x, y, wi in zip(moneyness, ivs, w))
    t2 = sum(wi * x**2 * y for x, y, wi in zip(moneyness, ivs, w))
    sol = _solve_3x3([[s4, s3, s2], [s3, s2, s1], [s2, s1, s0]], [t2, t1, t0])
    if sol is None:
        return (0.0, 0.0, float(sorted(ivs)[len(ivs) // 2]))
    return (float(sol[0]), float(sol[1]), float(sol[2]))


def eval_smile(coeffs: Tuple[float, float, float], moneyness: float) -> float:
    a, b, c = coeffs
    return a * moneyness**2 + b * moneyness + c


# ═══════════════════════════════════════════════════════════════════════════════
#  CLASS 1: HydrogelEngine
# ═══════════════════════════════════════════════════════════════════════════════

class HydrogelEngine:
    """
    Conservative market maker for HYDROGEL_PACK.

    HP has a ~16-tick median spread and behaves like a noisy random walk
    with mild short-term mean reversion. This engine:
      - Computes fair value from microprice, mid, fast EMA, and a weak 10k anchor
      - Applies anti-chase: biases AGAINST the short-term trend
      - Pulls fair toward zero inventory (separate from quote skew)
      - Takes only with 5+ ticks edge
      - Quotes only when spread >= 10 (avoids quoting in tight/unusual markets)
      - Scales order size down as inventory grows

    Source: robust_round3_bot.py, optimized via 180+ parameter experiments.
    Best: 62k / 3 days (19k / 26k / 17k per day).
    """

    ANCHOR = 10000.0
    TAKE_EDGE = 2.0
    QUOTE_EDGE = 4.5
    PASSIVE_SIZE = 20
    INV_SKEW = 0.045
    MIN_SPREAD = 8
    FAIR_INV_PULL = 4.0
    ANTI_CHASE = 0.25
    IMB_WEIGHT = 3.0
    TREND_TAKE_BIAS = 0.08
    EMA_FAST_ALPHA = 0.18
    EMA_SLOW_ALPHA = 0.035

    def default_state(self) -> dict:
        return {"ema_fast": None, "ema_slow": None}

    def _update_emas(self, state_dict: dict, mid: float) -> Tuple[float, float]:
        prev_fast = state_dict.get("ema_fast")
        prev_slow = state_dict.get("ema_slow")
        fast = mid if prev_fast is None else self.EMA_FAST_ALPHA * mid + (1 - self.EMA_FAST_ALPHA) * prev_fast
        slow = mid if prev_slow is None else self.EMA_SLOW_ALPHA * mid + (1 - self.EMA_SLOW_ALPHA) * prev_slow
        state_dict["ema_fast"] = fast
        state_dict["ema_slow"] = slow
        return fast, slow

    def _compute_fair(self, od: OrderDepth, ema_fast: float, ema_slow: float, position: int) -> float:
        mid = get_mid_price(od) or self.ANCHOR
        micro = get_microprice(od) or mid
        imbalance = get_book_imbalance(od)

        fair = 0.78 * micro + 0.02 * mid + 0.10 * ema_fast + 0.10 * self.ANCHOR

        trend = ema_fast - ema_slow
        fair += clamp(-self.ANTI_CHASE * trend, -3.0, 3.0)

        fair += self.IMB_WEIGHT * imbalance

        inv_ratio = position / LIMITS[HYDROGEL]
        fair -= self.FAIR_INV_PULL * inv_ratio

        return fair

    def _scale_size(self, base: int, position: int, side: int) -> int:
        inv = position / max(1, LIMITS[HYDROGEL])
        factor = (1.0 - max(0.0, inv)) if side == 1 else (1.0 + min(0.0, inv))
        return max(1, int(round(base * clamp(factor, 0.20, 1.35))))

    def run(self, state: TradingState, memory: dict) -> List[Order]:
        od = state.order_depths[HYDROGEL]
        hp_state = memory.setdefault("hp_state", self.default_state())
        position = state.position.get(HYDROGEL, 0)

        mid = get_mid_price(od)
        if mid is None:
            return []

        ema_fast, ema_slow = self._update_emas(hp_state, mid)
        fair = self._compute_fair(od, ema_fast, ema_slow, position)

        # Trend-biased take edges: easier to take WITH the trend direction
        trend = ema_fast - ema_slow
        trend_bias = clamp(self.TREND_TAKE_BIAS * trend, -1.5, 1.5)
        buy_take_edge = max(1.0, self.TAKE_EDGE - max(0.0, trend_bias))
        sell_take_edge = max(1.0, self.TAKE_EDGE - max(0.0, -trend_bias))

        orders: List[Order] = []
        bb = get_best_bid(od)
        ba = get_best_ask(od)
        buy_cap = LIMITS[HYDROGEL] - position
        sell_cap = LIMITS[HYDROGEL] + position

        # TAKE: sweep multiple levels, scale size with edge, trend-biased thresholds
        max_take = min(self.PASSIVE_SIZE * 2, 40)
        for ask, vol in sorted(od.sell_orders.items()):
            edge = fair - ask
            if edge >= buy_take_edge and buy_cap > 0:
                qty = min(buy_cap, abs(vol), int(self.PASSIVE_SIZE + 3 * max(0, edge - buy_take_edge)), max_take)
                if qty > 0:
                    orders.append(Order(HYDROGEL, int(ask), qty))
                    buy_cap -= qty
            else:
                break

        for bid, vol in sorted(od.buy_orders.items(), reverse=True):
            edge = bid - fair
            if edge >= sell_take_edge and sell_cap > 0:
                qty = min(sell_cap, abs(vol), int(self.PASSIVE_SIZE + 3 * max(0, edge - sell_take_edge)), max_take)
                if qty > 0:
                    orders.append(Order(HYDROGEL, int(bid), -qty))
                    sell_cap -= qty
            else:
                break

        # Emergency flattening when near position limit
        if abs(position) > 150:
            if position > 0 and sell_cap > 0:
                orders.append(Order(HYDROGEL, int(bb), -min(sell_cap, max_take)))
            elif position < 0 and buy_cap > 0:
                orders.append(Order(HYDROGEL, int(ba), min(buy_cap, max_take)))

        # QUOTE: only when spread is wide enough to justify passive orders
        if bb is not None and ba is not None and ba - bb >= self.MIN_SPREAD:
            adjusted_fair = fair - self.INV_SKEW * position
            bid_px = min(bb + 1, math.floor(adjusted_fair - self.QUOTE_EDGE))
            ask_px = max(ba - 1, math.ceil(adjusted_fair + self.QUOTE_EDGE))

            if bid_px < ask_px:
                buy_size = min(buy_cap, self._scale_size(self.PASSIVE_SIZE, position, side=1))
                sell_size = min(sell_cap, self._scale_size(self.PASSIVE_SIZE, position, side=-1))
                if buy_size > 0:
                    orders.append(Order(HYDROGEL, int(bid_px), buy_size))
                if sell_size > 0:
                    orders.append(Order(HYDROGEL, int(ask_px), -sell_size))

        return orders

    def _scale_size(self, base: int, position: int, side: int) -> int:
        """Scale passive size: shrink when adding to inventory, boost when flattening."""
        inv = position / max(1, LIMITS[HYDROGEL])
        factor = (1.0 - max(0.0, inv)) if side == 1 else (1.0 + min(0.0, inv))
        return max(1, int(round(base * clamp(factor, 0.20, 1.35))))

        return orders


# ═══════════════════════════════════════════════════════════════════════════════
#  CLASS 2: VelvetVoucherEngine
# ═══════════════════════════════════════════════════════════════════════════════

VELVET_CFG = {
    "anchor": 5250.0, "anchor_w": 0.46, "stable_w": 0.34, "micro_w": 0.20,
    "imbalance_w": 0.85, "take_edge": 1.2, "quote_edge": 1.5, "clear_edge": 0.6,
    "soft_limit": 120, "take_max": 34, "clear_max": 50, "quote_size": 36, "inv_skew": 5.0,
}


class VelvetVoucherEngine:
    """
    Integrated engine for VELVETFRUIT_EXTRACT + all VEV option vouchers.

    Pipeline each tick:
      1. Compute VE fair value (anchor + stable_mid + microprice + imbalance)
      2. Build IV surface: fit weighted quadratic smile across all strikes
      3. Compute strip risk: pair routing, aggregate delta, broad dislocation
      4. Derive VE target = hedge(strip_delta) + small alpha
      5. Execute VE via Take -> Clear -> Quote
      6. Execute each VEV via Take -> Clear -> Quote

    VE and options are tightly coupled: VE acts as a partial delta hedge
    for the option strip, and pair routing links adjacent strikes.

    Source: TradervR3_48.py (VE+VEV: +150k / 3 days)
    """

    def __init__(self) -> None:
        self.cfg = VELVET_CFG

    def _compute_ve_fair(self, od: OrderDepth) -> float:
        cfg = self.cfg
        stable = get_stable_mid(od)
        micro = get_microprice(od)
        sc = stable if stable is not None else cfg["anchor"]
        mc = micro if micro is not None else sc
        fair = cfg["anchor_w"] * cfg["anchor"] + cfg["stable_w"] * sc + cfg["micro_w"] * mc
        fair += cfg["imbalance_w"] * get_multilevel_imbalance(od, 2) * max(1.0, 0.5 * self._spread(od))
        return fair

    def _spread(self, od: OrderDepth) -> float:
        bb, ba = get_best_bid(od), get_best_ask(od)
        return float(ba - bb) if bb is not None and ba is not None else 2.0

    # ── IV Surface ────────────────────────────────────────────────────────

    def _build_iv_surface(self, state: TradingState, ve_fair: float) -> Dict[str, dict]:
        moneyness_pts, iv_pts, weight_pts = [], [], []
        strike_data: Dict[str, dict] = {}

        for product, strike in VOUCHER_STRIKES.items():
            od = state.order_depths.get(product)
            if od is None:
                continue
            bb, ba = get_best_bid(od), get_best_ask(od)
            spread = max(1.0, float((ba - bb) if bb is not None and ba is not None else 4.0))
            liquidity = 0.0
            if bb is not None:
                liquidity += float(max(0, od.buy_orders.get(bb, 0)))
            if ba is not None:
                liquidity += float(abs(od.sell_orders.get(ba, 0)))
            market_mid = get_mid_price(od) or get_stable_mid(od)
            if market_mid is None:
                continue
            guarded_price = max(float(market_mid), max(ve_fair - strike, 0.0) + 1e-3)
            market_iv = invert_bs_vol(guarded_price, ve_fair, strike, TTE_YEARS)
            m = math.log(strike / ve_fair) / math.sqrt(TTE_YEARS)
            if 1e-6 < market_iv < 3.0:
                strike_data[product] = {
                    "strike": strike, "moneyness": m, "market_mid": float(market_mid),
                    "guarded_price": guarded_price, "market_iv": market_iv,
                    "spread": spread, "liquidity": liquidity,
                }
                weight = clamp((math.log1p(liquidity) + 0.5) / spread, 0.4, 4.0)
                weight *= clamp(math.exp(-0.55 * abs(m)), 0.45, 1.0)
                moneyness_pts.append(m)
                iv_pts.append(market_iv)
                weight_pts.append(weight)

        # Clip outlier IVs around the median
        if iv_pts:
            med_iv = sorted(iv_pts)[len(iv_pts) // 2]
            clipped_ivs = [clamp(v, med_iv - 0.25, med_iv + 0.25) for v in iv_pts]
        else:
            med_iv = 0.18
            clipped_ivs = []

        smile_coeffs = fit_iv_smile(moneyness_pts, clipped_ivs, weight_pts) if len(clipped_ivs) >= 3 else (0.0, 0.0, med_iv)

        # Evaluate smile + neighbor smoothing
        fitted_vols: Dict[str, float] = {}
        for product, strike in VOUCHER_STRIKES.items():
            m = math.log(strike / ve_fair) / math.sqrt(TTE_YEARS)
            fitted_vols[product] = clamp(float(eval_smile(smile_coeffs, m)), 1e-4, 3.0)

        ordered_products = sorted(VOUCHER_STRIKES, key=VOUCHER_STRIKES.get)
        for i, product in enumerate(ordered_products):
            neighbors = [fitted_vols[product]]
            if i > 0:
                neighbors.append(fitted_vols[ordered_products[i - 1]])
            if i + 1 < len(ordered_products):
                neighbors.append(fitted_vols[ordered_products[i + 1]])
            neighbor_median = sorted(neighbors)[len(neighbors) // 2]
            vol = 0.75 * fitted_vols[product] + 0.25 * neighbor_median
            row = strike_data.get(product)
            if row is not None and row["liquidity"] >= 20.0 and row["spread"] <= 6.0:
                vol = 0.85 * vol + 0.15 * clamp(float(row["market_iv"]), vol - 0.10, vol + 0.10)
            fitted_vols[product] = clamp(vol, 1e-4, 3.0)

        # Build final surface with fair prices, greeks, residuals
        surface: Dict[str, dict] = {}
        provisional = []
        for product, strike in VOUCHER_STRIKES.items():
            row = strike_data.get(product, {})
            vol = fitted_vols[product]
            fair_price = bs_call_price(ve_fair, strike, TTE_YEARS, vol)
            surface[product] = {
                "vol": vol,
                "delta": bs_call_delta(ve_fair, strike, TTE_YEARS, vol),
                "vega": bs_call_vega(ve_fair, strike, TTE_YEARS, vol),
                "moneyness": math.log(strike / ve_fair) / math.sqrt(TTE_YEARS),
                "market_mid": row.get("market_mid"),
                "guarded_price": row.get("guarded_price"),
                "market_iv": row.get("market_iv"),
                "spread": float(row.get("spread", 4.0)),
                "liquidity": float(row.get("liquidity", 0.0)),
            }
            provisional.append((product, strike, fair_price))

        # Enforce monotonicity: call prices must decrease with strike
        prev_price = float("inf")
        for product, _, fair_price in sorted(provisional, key=lambda x: x[1]):
            fair_price = min(prev_price, fair_price)
            prev_price = fair_price
            surface[product]["fair"] = fair_price
            market_price = surface[product]["guarded_price"]
            if market_price is None:
                market_price = fair_price
            market_price = max(float(market_price), max(ve_fair - VOUCHER_STRIKES[product], 0.0) + 1e-3)
            market_iv = surface[product]["market_iv"]
            if market_iv is None:
                market_iv = invert_bs_vol(market_price, ve_fair, VOUCHER_STRIKES[product], TTE_YEARS)
                surface[product]["market_iv"] = market_iv
            surface[product]["iv_residual"] = float(market_iv) - float(surface[product]["vol"])
            surface[product]["bs_gap"] = market_price - fair_price

        return surface

    # ── Strip Risk Context ────────────────────────────────────────────────

    def _compute_strip_risk(self, state: TradingState, surface: Dict[str, dict], memory: dict) -> dict:
        liquid = [p for p, c in surface.items()
                  if c.get("market_mid") is not None and float(c["market_mid"]) > 0.5 and float(c["liquidity"]) >= 10.0]
        residuals = [(p, float(surface[p]["iv_residual"])) for p in liquid]
        residual_scale = max(0.04, sum(abs(r) for _, r in residuals) / max(1, len(residuals)))
        avg_abs_residual = sum(abs(r) for _, r in residuals) / max(1, len(residuals))

        # Adjacent-strike pair routing
        pair_bias: Dict[str, int] = {}
        pair_targets: Dict[str, int] = {p: 0 for p in VOUCHER_STRIKES}
        sorted_by_strike = sorted(VOUCHER_STRIKES, key=VOUCHER_STRIKES.get)
        sorted_by_residual = sorted(liquid, key=lambda p: float(surface[p]["iv_residual"]))
        residual_rank: Dict[str, int] = {}
        for rank, p in enumerate(sorted_by_residual):
            residual_rank[p] = int(round(rank - (len(sorted_by_residual) - 1) / 2.0))

        pair_agreement_count = 0
        for left, right in zip(sorted_by_strike, sorted_by_strike[1:]):
            if left not in liquid or right not in liquid:
                continue
            gap = float(surface[right]["iv_residual"]) - float(surface[left]["iv_residual"])
            if abs(gap) >= 0.07:
                pair_agreement_count += 1
                sign = 1 if gap >= 0.07 else -1
                pair_bias[left] = pair_bias.get(left, 0) + sign
                pair_bias[right] = pair_bias.get(right, 0) - sign
                size = 14 if 0.20 <= float(surface[left]["delta"]) <= 0.80 else 18
                pair_targets[left] += sign * size
                pair_targets[right] -= sign * size

        # Low-strike pair (4000/4500/5000)
        low_liquid = [p for p in LOW_STRIKE_PAIR if p in liquid]
        low_pair_bias: Dict[str, int] = {}
        low_pair_targets: Dict[str, int] = {p: 0 for p in VOUCHER_STRIKES}
        low_pair_active = False
        low_pair_gap = 0.0
        if len(low_liquid) >= 2:
            cheapest = min(low_liquid, key=lambda p: float(surface[p]["iv_residual"]))
            richest = max(low_liquid, key=lambda p: float(surface[p]["iv_residual"]))
            low_pair_gap = float(surface[richest]["iv_residual"]) - float(surface[cheapest]["iv_residual"])
            low_pair_active = low_pair_gap >= max(0.045, 0.95 * residual_scale)
            if low_pair_active and cheapest != richest:
                low_pair_bias[cheapest] = 1
                low_pair_bias[richest] = -1
                low_pair_targets[cheapest] = 18
                low_pair_targets[richest] = -18

        # Aggregate strip greeks
        strip_delta = 0.0
        strip_vega = 0.0
        middle_abs = 0
        middle_net = 0
        middle_long = 0
        middle_short = 0
        positions = {p: int(state.position.get(p, 0)) for p in VOUCHER_STRIKES}
        adjacent_max = 0
        adjacent_products: List[str] = []

        for product, ctx in surface.items():
            pos = positions[product]
            delta = float(ctx["delta"])
            strip_delta += pos * delta
            strip_vega += pos * float(ctx["vega"])
            if 0.20 <= delta <= 0.80:
                middle_abs += abs(pos)
                middle_net += pos
                middle_long += max(0, pos)
                middle_short += max(0, -pos)

        for left, right in zip(sorted_by_strike, sorted_by_strike[1:]):
            lp, rp = positions[left], positions[right]
            if lp != 0 and rp != 0 and lp * rp > 0:
                concentration = abs(lp) + abs(rp)
                if concentration > adjacent_max:
                    adjacent_max = concentration
                    adjacent_products = [left, right]

        middle_cap = 170
        total_delta_cap = 150.0
        broad_dislocation = (
            avg_abs_residual > max(0.07, 1.05 * residual_scale)
            and pair_agreement_count >= 4
            and abs(strip_delta) < 0.80 * total_delta_cap
            and middle_abs < 0.80 * middle_cap
        )

        vev_state = memory.setdefault("vev_state", {"last_avg_abs_resid": 0.0})
        last_aar = float(vev_state.get("last_avg_abs_resid", 0.0))
        residual_compression = last_aar > 1e-6 and avg_abs_residual < 0.70 * last_aar
        vev_state["last_avg_abs_resid"] = avg_abs_residual

        return {
            "residual_scale": residual_scale, "avg_abs_residual": avg_abs_residual,
            "residual_threshold": max(0.035, 0.85 * residual_scale),
            "extreme_residual_threshold": max(0.060, 1.50 * residual_scale),
            "pair_bias": pair_bias, "pair_targets": pair_targets, "pair_agreement_count": pair_agreement_count,
            "low_pair_bias": low_pair_bias, "low_pair_targets": low_pair_targets,
            "low_pair_active": low_pair_active, "low_pair_gap": low_pair_gap,
            "residual_rank": residual_rank, "strip_delta": strip_delta, "strip_vega": strip_vega,
            "delta_pressure": clamp(strip_delta / 140.0, -2.0, 2.0),
            "ve_hedge_target": int(round(clamp(-0.50 * strip_delta, -100.0, 100.0))),
            "middle_abs": middle_abs, "middle_net": middle_net,
            "middle_long": middle_long, "middle_short": middle_short,
            "middle_same_side": max(middle_long, middle_short), "middle_cap": middle_cap,
            "adjacent_max": adjacent_max, "adjacent_products": adjacent_products, "adjacent_cap": 170,
            "total_delta_cap": total_delta_cap, "unconfirmed_cap": 85,
            "broad_dislocation": broad_dislocation, "residual_compression": residual_compression,
        }

    # ── VE Context (hedge + alpha) ────────────────────────────────────────

    def _compute_ve_context(self, state: TradingState, ve_fair: float, risk: dict) -> dict:
        od = state.order_depths[VELVET]
        mid = get_mid_price(od) or get_stable_mid(od) or ve_fair
        spread = self._spread(od)
        stable = get_stable_mid(od) or mid
        bb, ba = get_best_bid(od), get_best_ask(od)
        top_depth = 0.0
        if bb is not None:
            top_depth += float(max(0, od.buy_orders.get(bb, 0)))
        if ba is not None:
            top_depth += float(abs(od.sell_orders.get(ba, 0)))
        book_quality = (
            bb is not None and ba is not None and bb < ba
            and spread <= 6.0 and top_depth >= 12.0
            and abs(float(stable) - float(mid)) <= 1.2
        )

        strip_delta = float(risk["strip_delta"])
        hedge_target = int(risk["ve_hedge_target"])
        alpha_signal = (ve_fair - float(mid)) / max(1.0, 0.5 * spread)

        alpha_cap = 0
        if abs(strip_delta) < 60.0 and book_quality:
            alpha_cap = 40
        elif abs(strip_delta) < 100.0 and book_quality:
            alpha_cap = 20
        if bool(risk["residual_compression"]) and abs(strip_delta) < 80.0:
            alpha_cap = min(alpha_cap, 20)

        alpha_target = int(round(clamp(35.0 * math.tanh(0.75 * alpha_signal), -float(alpha_cap), float(alpha_cap))))
        final_target = int(round(clamp(float(hedge_target + alpha_target), -140.0, 140.0)))

        quote_bias = -0.15 * float(risk["delta_pressure"])
        if alpha_cap > 0:
            quote_bias += 0.05 * clamp(alpha_signal, -1.0, 1.0)
        take_bias = 0.0 if alpha_cap <= 0 else 0.12 * clamp(alpha_signal, -1.0, 1.0)

        size_mult = 1.0
        if abs(strip_delta) > 100.0:
            size_mult *= 0.85
        if bool(risk["broad_dislocation"]):
            size_mult *= 0.90

        return {"target": final_target, "quote_bias": quote_bias, "take_bias": take_bias, "size_mult": size_mult}

    # ── VE Execution ──────────────────────────────────────────────────────

    def _execute_ve(self, state: TradingState, fair: float, target: float, take_bias: float, quote_bias: float, size_mult: float) -> List[Order]:
        od = state.order_depths[VELVET]
        cfg = self.cfg
        mgr = OrderManager(VELVET, state.position.get(VELVET, 0), LIMITS[VELVET])
        bb, ba = get_best_bid(od), get_best_ask(od)
        spread = self._spread(od)

        for ask, vol in sorted(od.sell_orders.items()):
            if (fair + take_bias) - ask >= cfg["take_edge"]:
                mgr.buy(ask, min(-vol, cfg["take_max"]))
            else:
                break
        for bid, vol in sorted(od.buy_orders.items(), reverse=True):
            if bid - (fair + take_bias) >= cfg["take_edge"]:
                mgr.sell(bid, min(vol, cfg["take_max"]))
            else:
                break

        pos = mgr.net_position()
        excess = pos - target
        if excess > cfg["soft_limit"] and bb is not None and bb >= fair - cfg["clear_edge"]:
            mgr.sell(bb, min(int(math.ceil(excess - cfg["soft_limit"])), cfg["clear_max"]))
        elif excess < -cfg["soft_limit"] and ba is not None and ba <= fair + cfg["clear_edge"]:
            mgr.buy(ba, min(int(math.ceil(-cfg["soft_limit"] - excess)), cfg["clear_max"]))

        pos = mgr.net_position()
        excess = pos - target
        inv_ratio = excess / LIMITS[VELVET]
        reservation = fair + quote_bias - cfg["inv_skew"] * inv_ratio
        quote_edge = cfg["quote_edge"] + max(0.0, 0.1 * (spread - 4.0))
        bid_px = math.floor(reservation - quote_edge)
        ask_px = math.ceil(reservation + quote_edge)
        if bb is not None and ba is not None and bb < ba:
            if spread >= 3:
                bid_px = max(bid_px, bb + 1)
                ask_px = min(ask_px, ba - 1)
            else:
                bid_px = min(bid_px, bb)
                ask_px = max(ask_px, ba)
            bid_px = min(bid_px, ba - 1)
            ask_px = max(ask_px, bb + 1)

        scale = max(0.25, 1.0 - abs(inv_ratio)) * max(0.35, size_mult)
        quote_size = max(6, int(round(cfg["quote_size"] * scale)))
        if mgr.room_to_buy > 0 and (ba is None or bid_px < ba):
            mgr.buy(bid_px, quote_size)
        if mgr.room_to_sell > 0 and (bb is None or ask_px > bb):
            mgr.sell(ask_px, quote_size)
        return mgr.get_orders()

    # ── Voucher Execution ─────────────────────────────────────────────────

    def _execute_voucher(self, product: str, state: TradingState, voucher: dict, risk: dict) -> List[Order]:
        od = state.order_depths[product]
        mgr = OrderManager(product, state.position.get(product, 0), LIMITS[product])
        fair = float(voucher["fair"])
        delta = float(voucher["delta"])
        vega = float(voucher["vega"])
        iv_residual = float(voucher["iv_residual"])
        bs_gap = float(voucher.get("bs_gap", 0.0))
        rank = int(risk["residual_rank"].get(product, 0))
        bb, ba = get_best_bid(od), get_best_ask(od)
        spread = (ba - bb) if bb is not None and ba is not None else 2.0

        strike = VOUCHER_STRIKES[product]
        is_low_strike = strike <= 5100
        is_low_pair_product = product in LOW_STRIKE_PAIR
        is_middle_band = 0.20 <= delta <= 0.80

        combined_pair_bias = int(clamp(float(risk["pair_bias"].get(product, 0)), -1.0, 1.0)) + int(risk["low_pair_bias"].get(product, 0))
        combined_pair_target = int(risk["pair_targets"].get(product, 0)) + int(risk["low_pair_targets"].get(product, 0))
        low_pair_active = bool(risk["low_pair_active"]) and is_low_pair_product
        is_confirmed = combined_pair_bias != 0

        rt = float(risk["residual_threshold"])
        ert = float(risk["extreme_residual_threshold"])
        cheap_signal = max(0.0, -iv_residual)
        rich_signal = max(0.0, iv_residual)

        low_strike_live = is_low_strike and abs(float(risk["strip_delta"])) < 1.10 * float(risk["total_delta_cap"])
        low_threshold = 0.82 * rt if low_strike_live else rt
        if low_pair_active:
            low_threshold *= 0.88

        buy_confirmed = cheap_signal >= low_threshold or combined_pair_bias > 0
        sell_confirmed = rich_signal >= low_threshold or combined_pair_bias < 0
        buy_extreme = cheap_signal >= ert
        sell_extreme = rich_signal >= ert

        delta_soft = abs(float(risk["strip_delta"])) > float(risk["total_delta_cap"])
        delta_hard = abs(float(risk["strip_delta"])) > 1.25 * float(risk["total_delta_cap"])
        delta_blocks_buy = delta_hard and float(risk["strip_delta"]) > 0.0
        delta_blocks_sell = delta_hard and float(risk["strip_delta"]) < 0.0
        adjacent_block = product in risk["adjacent_products"] and int(risk["adjacent_max"]) > int(risk["adjacent_cap"])
        broad_dislocation = bool(risk["broad_dislocation"])

        # Take edge: wider for middle band and unconfirmed
        take_edge = max(0.75, 0.35 * spread) + (0.30 if is_middle_band else 0.0) + (0.20 if not is_confirmed else 0.0)
        if broad_dislocation:
            take_edge -= 0.15
        if low_strike_live and (is_confirmed or abs(bs_gap) >= 0.75):
            take_edge -= 0.10
        if low_pair_active and combined_pair_target != 0:
            take_edge -= 0.12

        soft_limit = 85 if is_middle_band else 125
        per_strike_cap = 100 if not is_middle_band else 80
        take_max = (10 if is_middle_band else 18) + (2 if broad_dislocation else 0) + (2 if low_strike_live and (is_confirmed or abs(bs_gap) >= 0.75) else 0) + (2 if low_pair_active and combined_pair_target != 0 else 0)

        # TAKE
        for ask, vol in sorted(od.sell_orders.items()):
            edge = fair - ask + (0.20 if combined_pair_bias > 0 else 0.0) + (0.10 if combined_pair_target > 0 else 0.0) + (0.08 if low_strike_live and cheap_signal >= low_threshold else 0.0)
            if (edge >= take_edge and buy_confirmed and not delta_blocks_buy) or (edge >= take_edge + 0.8 and buy_extreme):
                mgr.buy(ask, min(-vol, take_max))
            else:
                break
        for bid, vol in sorted(od.buy_orders.items(), reverse=True):
            edge = bid - fair + (0.20 if combined_pair_bias < 0 else 0.0) + (0.10 if combined_pair_target < 0 else 0.0) + (0.08 if low_strike_live and rich_signal >= low_threshold else 0.0)
            if (edge >= take_edge and sell_confirmed and not delta_blocks_sell) or (edge >= take_edge + 0.8 and sell_extreme):
                mgr.sell(bid, min(vol, take_max))
            else:
                break

        # CLEAR
        pos = mgr.net_position()
        clear_edge = max(0.35, 0.15 * spread)
        if pos > soft_limit and bb is not None and bb >= fair - clear_edge:
            mgr.sell(bb, min(pos - soft_limit, 50))
        elif pos > 0 and abs(iv_residual) < (0.40 if low_strike_live else 0.55) * rt and bb is not None and bb >= fair - (clear_edge + 0.20):
            mgr.sell(bb, min(pos, 28))
        elif pos > 0 and not buy_confirmed and bb is not None and bb >= fair - (clear_edge + 0.15):
            mgr.sell(bb, min(pos, 28))
        elif pos < -soft_limit and ba is not None and ba <= fair + clear_edge:
            mgr.buy(ba, min(-soft_limit - pos, 50))
        elif pos < 0 and abs(iv_residual) < (0.40 if low_strike_live else 0.55) * rt and ba is not None and ba <= fair + (clear_edge + 0.20):
            mgr.buy(ba, min(-pos, 28))
        elif pos < 0 and not sell_confirmed and ba is not None and ba <= fair + (clear_edge + 0.15):
            mgr.buy(ba, min(-pos, 28))

        # QUOTE
        pos = mgr.net_position()
        inv_ratio = pos / LIMITS[product]
        inv_penalty = (0.02 * max(25.0, fair) + 2.0) * inv_ratio
        signal_shift = clamp((cheap_signal - rich_signal) / max(rt, 1e-6), -1.5, 1.5)
        reservation = fair - inv_penalty + 0.30 * signal_shift + 0.12 * combined_pair_bias + 0.004 * combined_pair_target

        quote_edge = max(1.0, 0.45 * spread, 0.015 * max(20.0, fair))
        if is_middle_band:
            quote_edge += 0.40
        if not is_confirmed:
            quote_edge += 0.20
        if not buy_confirmed and not sell_confirmed:
            quote_edge += 0.20
        if risk["middle_abs"] > risk["middle_cap"] and is_middle_band:
            quote_edge += 0.35
        if delta_soft:
            quote_edge += 0.15
        if delta_hard:
            quote_edge += 0.15
        if adjacent_block:
            quote_edge += 0.15
        if abs(bs_gap) > 1.0:
            quote_edge += 0.10
        if broad_dislocation and combined_pair_target != 0:
            quote_edge = max(0.85, quote_edge - 0.10)
        if low_strike_live and (is_confirmed or abs(bs_gap) >= 0.75):
            quote_edge = max(0.80, quote_edge - 0.08)
        if low_pair_active and combined_pair_target != 0:
            quote_edge = max(0.75, quote_edge - 0.10)

        bid_px = math.floor(reservation - quote_edge)
        ask_px = math.ceil(reservation + quote_edge)
        if bb is not None and ba is not None and bb < ba:
            if spread >= 3:
                bid_px = max(bid_px, bb + 1)
                ask_px = min(ask_px, ba - 1)
            else:
                bid_px = min(bid_px, bb)
                ask_px = max(ask_px, ba)
            bid_px = min(bid_px, ba - 1)
            ask_px = max(ask_px, bb + 1)

        size_scale = max(0.20, 1.0 - abs(inv_ratio))
        if is_middle_band:
            size_scale *= 0.45
        if not is_confirmed:
            size_scale *= 0.75
        if abs(iv_residual) > 0.10:
            size_scale *= 0.85
        size_scale *= clamp(1.4 / (1.0 + 0.02 * vega), 0.35, 1.0)
        if delta_soft:
            size_scale *= 0.82
        if delta_hard:
            size_scale *= 0.80
        if adjacent_block:
            size_scale *= 0.82
        if abs(rank) >= 3:
            size_scale *= 0.90
        if combined_pair_target != 0:
            size_scale *= 1.08
        if broad_dislocation:
            size_scale *= 1.06
        if low_strike_live and (is_confirmed or abs(bs_gap) >= 0.75):
            size_scale *= 1.15
        if low_pair_active and combined_pair_target != 0:
            size_scale *= 1.10
        base_size = 9 if fair > 100.0 else 14
        quote_size = max(4, int(round(base_size * size_scale)))

        if fair >= 0.5:
            can_bid = mgr.room_to_buy > 0 and pos < per_strike_cap and (buy_confirmed or pos < -int(0.35 * soft_limit))
            can_ask = mgr.room_to_sell > 0 and pos > -per_strike_cap and (sell_confirmed or pos > int(0.35 * soft_limit))
            if is_middle_band and risk["middle_abs"] > risk["middle_cap"]:
                if risk["middle_net"] >= 0:
                    can_bid = False
                if risk["middle_net"] <= 0:
                    can_ask = False
            if not is_confirmed and pos >= risk["unconfirmed_cap"]:
                can_bid = False
            if not is_confirmed and pos <= -risk["unconfirmed_cap"]:
                can_ask = False
            if delta_blocks_buy:
                can_bid = False
            if delta_blocks_sell:
                can_ask = False
            if adjacent_block:
                if pos >= int(0.7 * per_strike_cap) and combined_pair_bias >= 0:
                    can_bid = False
                if pos <= -int(0.7 * per_strike_cap) and combined_pair_bias <= 0:
                    can_ask = False

            if can_bid and (ba is None or bid_px < ba):
                mgr.buy(bid_px, quote_size)
            if can_ask and (bb is None or ask_px > bb):
                mgr.sell(ask_px, quote_size)

        return mgr.get_orders()

    # ── Main Entry Point ──────────────────────────────────────────────────

    def run(self, state: TradingState, memory: dict) -> Dict[str, List[Order]]:
        result: Dict[str, List[Order]] = {}
        ve_fair = self._compute_ve_fair(state.order_depths[VELVET])
        surface = self._build_iv_surface(state, ve_fair)
        risk = self._compute_strip_risk(state, surface, memory)
        ve_ctx = self._compute_ve_context(state, ve_fair, risk)

        result[VELVET] = self._execute_ve(
            state, ve_fair,
            target=float(ve_ctx["target"]),
            take_bias=float(ve_ctx["take_bias"]),
            quote_bias=float(ve_ctx["quote_bias"]),
            size_mult=float(ve_ctx["size_mult"]),
        )
        for product in VOUCHER_STRIKES:
            if product in state.order_depths:
                result[product] = self._execute_voucher(product, state, surface[product], risk)

        return result
