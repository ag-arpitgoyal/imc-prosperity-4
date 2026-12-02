"""
Black-Scholes options market maker + delta hedge for VELVETFRUIT_EXTRACT options.

Strategy overview
-----------------
Near-ATM options (K = 5000–5500) are market-made using BS fair value at a
hard-coded vol of 20% (derived from Round 3 data analysis; all six liquid
strikes cluster tightly at 19.6–20.0% annualised IV with the correct 8-day
TTE).

Deep ITM (K = 4000, 4500) are priced at intrinsic only – no time value to
trade against. Deep OTM (K = 6000, 6500) are mostly 0/1 ticks wide and too
illiquid to make a market on reliably. Both are skipped.

The underlying VELVETFRUIT_EXTRACT is traded to maintain approximate delta
neutrality across the whole option book.

Time-to-expiry
--------------
TTE at round start (day 0, ts 0) = 8 trading days.
TTE (days)  = 8 − (day + timestamp / 1_000_000)
TTE (years) = TTE_days / 252

Day transitions are detected by watching for timestamp resets (new ts < prev ts).
"""

import math
from datamodel import TradingState
from strategies.strategy import Strategy, JSON

# ── Constants ─────────────────────────────────────────────────────────────────

TTE_AT_START = 8       # trading days remaining at ts=0 of day 0
UNDERLYING   = "VELVETFRUIT_EXTRACT"

# Strikes we actually market-make on (near-ATM, liquid)
ACTIVE_STRIKES: list[int] = [5000, 5100, 5200, 5300, 5400, 5500]

# Vol surface (annualised) from Round 3 notebook analysis.
# All active strikes cluster at ~20%; keep as a dict for easy extension.
VOL_SURFACE: dict[int, float] = {
    5000: 0.20,
    5100: 0.20,
    5200: 0.20,
    5300: 0.20,
    5400: 0.20,
    5500: 0.20,
}

# ── Math helpers (no scipy in competition) ────────────────────────────────────

def _ncdf(x: float) -> float:
    """Standard normal CDF via erfc."""
    return 0.5 * math.erfc(-x / math.sqrt(2))

def bs_call(S: float, K: float, T: float, sigma: float) -> float:
    """European call price, r = 0."""
    if T <= 1e-8 or sigma <= 1e-8 or S <= 0:
        return max(S - K, 0.0)
    sq = math.sqrt(T)
    d1 = (math.log(S / K) + 0.5 * sigma ** 2 * T) / (sigma * sq)
    d2 = d1 - sigma * sq
    return S * _ncdf(d1) - K * _ncdf(d2)

def bs_delta(S: float, K: float, T: float, sigma: float) -> float:
    """Delta of a European call."""
    if T <= 1e-8 or sigma <= 1e-8 or S <= 0:
        return 1.0 if S > K else 0.0
    d1 = (math.log(S / K) + 0.5 * sigma ** 2 * T) / (sigma * math.sqrt(T))
    return _ncdf(d1)

# ── Shared utilities ──────────────────────────────────────────────────────────

def _underlying_mid(state: TradingState) -> float | None:
    od = state.order_depths.get(UNDERLYING)
    if not od or not od.buy_orders or not od.sell_orders:
        return None
    return (max(od.buy_orders) + min(od.sell_orders)) / 2.0

def _tte_years(day: int, timestamp: int) -> float:
    remaining = TTE_AT_START - (day + timestamp / 1_000_000)
    return max(remaining, 0.0) / 252

# ── Options market-making strategy ───────────────────────────────────────────

class OptionsMMStrategy(Strategy):
    """
    Market makes one VEV_XXXX call option using Black-Scholes fair value.

    Parameters
    ----------
    symbol      : e.g. "VEV_5300"
    strike      : integer strike, e.g. 5300
    spread_half : half the bid-ask spread we quote, in price ticks
    max_pos     : max absolute position we'll carry (≤ position limit)
    skew_ticks  : inventory skew sensitivity (ticks per max-pos unit)
    """

    def __init__(
        self,
        symbol: str,
        strike: int,
        spread_half: int = 2,
        max_pos: int = 50,
        skew_ticks: float = 1.0,
    ) -> None:
        super().__init__(symbol)
        self.strike      = strike
        self.spread_half = spread_half
        self.max_pos     = min(max_pos, self.limit)
        self.skew_ticks  = skew_ticks
        self.sigma       = VOL_SURFACE[strike]
        self.day         = 0
        self.prev_ts     = -1

    def act(self, state: TradingState) -> None:
        ts = state.timestamp
        if ts < self.prev_ts:            # day boundary
            self.day += 1
        self.prev_ts = ts

        S = _underlying_mid(state)
        if S is None:
            return

        T    = _tte_years(self.day, ts)
        fair = bs_call(S, self.strike, T, self.sigma)

        od = state.order_depths.get(self.symbol)
        if not od:
            return

        position = state.position.get(self.symbol, 0)

        # Inventory skew: lean the fair value away from our current position
        # so we naturally encourage mean-reversion of inventory.
        inv_ratio = position / self.max_pos          # in [-1, +1]
        skew      = inv_ratio * self.skew_ticks
        adj_fair  = fair - skew

        bid_price = max(round(adj_fair) - self.spread_half, 1)
        ask_price = round(adj_fair) + self.spread_half

        to_buy  = self.max_pos - position   # room to go longer
        to_sell = self.max_pos + position   # room to go shorter

        buy_orders  = od.buy_orders  or {}
        sell_orders = od.sell_orders or {}

        # ── Active: lift cheap asks / hit rich bids ────────────────────────
        for ask, vol in sorted(sell_orders.items()):
            if ask < bid_price and to_buy > 0:
                qty = min(to_buy, -vol)
                if qty > 0:
                    self.buy(ask, qty, "take_cheap")
                    to_buy -= qty

        for bid, vol in sorted(buy_orders.items(), reverse=True):
            if bid > ask_price and to_sell > 0:
                qty = min(to_sell, vol)
                if qty > 0:
                    self.sell(bid, qty, "take_rich")
                    to_sell -= qty

        # ── Passive: post limit orders at our quoted spread ────────────────
        if to_buy > 0 and bid_price > 0:
            # Don't cross into the ask
            if sell_orders:
                bid_price = min(bid_price, min(sell_orders) - 1)
            if bid_price > 0:
                self.buy(bid_price, to_buy, "mm_bid")

        if to_sell > 0:
            # Don't cross into the bid
            if buy_orders:
                ask_price = max(ask_price, max(buy_orders) + 1)
            self.sell(ask_price, to_sell, "mm_ask")

    def save(self) -> JSON:
        return {"day": self.day, "prev_ts": self.prev_ts}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            self.day     = int(data.get("day",     0))
            self.prev_ts = int(data.get("prev_ts", -1))


# ── Delta-hedge strategy for the underlying ───────────────────────────────────

class VEDeltaHedgeStrategy(Strategy):
    """
    Maintains approximate delta neutrality by trading VELVETFRUIT_EXTRACT
    against the aggregate delta from all VEV option positions.

    At each tick:
      net_delta  = Σ position_i * delta_i   (over all active strikes)
      short_hedge = -ve_position             (underlying offsets delta)
      hedge_gap  = net_delta - short_hedge
      → sell/buy `floor(hedge_gap * hedge_fraction)` units of underlying

    Parameters
    ----------
    hedge_fraction : what fraction of the gap to close per tick (< 1 avoids
                     thrashing; the gap closes over several ticks)
    max_pos        : cap on underlying position used for hedging
    """

    def __init__(
        self,
        symbol: str,
        min_hedge_units: int = 15,
        max_pos: int = 150,
    ) -> None:
        super().__init__(symbol)
        self.min_hedge_units = min_hedge_units
        self.max_pos         = min(max_pos, self.limit)
        self.day             = 0
        self.prev_ts         = -1

    def act(self, state: TradingState) -> None:
        ts = state.timestamp
        if ts < self.prev_ts:
            self.day += 1
        self.prev_ts = ts

        od = state.order_depths.get(self.symbol)
        if not od or not od.buy_orders or not od.sell_orders:
            return

        S = (max(od.buy_orders) + min(od.sell_orders)) / 2.0
        T = _tte_years(self.day, ts)
        mid_price = round(S)

        # Net delta of the whole option book
        net_delta = 0.0
        for K in ACTIVE_STRIKES:
            sym = f"VEV_{K}"
            pos = state.position.get(sym, 0)
            if pos == 0:
                continue
            sigma = VOL_SURFACE[K]
            net_delta += pos * bs_delta(S, K, T, sigma)

        # Our existing underlying position already hedges part of the delta.
        # A short VE position of P contributes +P to delta coverage.
        ve_pos = state.position.get(self.symbol, 0)
        current_hedge = -ve_pos

        hedge_gap = round(net_delta - current_hedge)

        # Only act when the imbalance is large enough to be worth trading.
        if abs(hedge_gap) < self.min_hedge_units:
            return

        if hedge_gap > 0:
            # Net long delta → sell underlying passively at mid to flatten
            cap = min(hedge_gap, self.max_pos + ve_pos)
            if cap > 0:
                self.sell(mid_price, cap, "delta_hedge_passive")

        else:
            # Net short delta → buy underlying passively at mid to flatten
            cap = min(-hedge_gap, self.max_pos - ve_pos)
            if cap > 0:
                self.buy(mid_price, cap, "delta_hedge_passive")

    def save(self) -> JSON:
        return {"day": self.day, "prev_ts": self.prev_ts}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            self.day     = int(data.get("day",     0))
            self.prev_ts = int(data.get("prev_ts", -1))
