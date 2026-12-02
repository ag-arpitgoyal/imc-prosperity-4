from datamodel import Symbol
from strategies.strategy import limits, strategies, logger
from strategies.active_trending import ActiveTrendingStrategy
from strategies.basic import BasicBoundsStrategy
from strategies.buy_and_hold import BuyAndHoldStrategy
from strategies.carpet import CarpetStrategy
from strategies.debug import DebugBuyStrategy
from strategies.ensemble import (
    WeightedEnsembleStrategy,
    FallbackEnsembleStrategy,
    EnsembledPricingStrategy,
)
from strategies.liquidity_probe import LiquidityProbeStrategy
from strategies.market_making import (
    MidPriceStrategy,
    MidPriceWorstStrategy,
    SMAPricingStrategy,
    EMAPricingStrategy,
    FixedPriceStrategy,
    MicropriceStrategy,
    Level2PricingStrategy,
    VolumeWeightedPricingStrategy,
    LinearDriftStrategy,
    BlendedAnchorPricingStrategy,
)
from strategies.mean_reversion import MeanReversionStrategy
from strategies.micro_trend import MicroTrendStrategy
from strategies.obi_skewed_mm import OBISkewedMarketMakingStrategy
from strategies.orderbook_imbalance import OrderbookImbalanceStrategy
from strategies.pairs_trading import PairsTradingStrategy
from strategies.strategy import PricingStrategy, Strategy
from strategies.trader import Trader
from strategies.trend_following import TrendFollowingStrategy
from strategies.vwap import VWAPReversionStrategy
from strategies.smart_bounds import SmartBoundsStrategy
from strategies.z_score import ZScoreStrategy

ACO = "ASH_COATED_OSMIUM"
IPR = "INTARIAN_PEPPER_ROOT"

true = True
false = False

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

aco_price_strat = SMAPricingStrategy(
    ACO, window_size=4, child=MidPriceWorstStrategy(ACO)
)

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

aco_mm_price_child = Level2PricingStrategy(ACO, max_age_ticks=15)
aco_mm_price_strat = SMAPricingStrategy(
    ACO, window_size=15, child=aco_mm_price_child
)
BasicBoundsStrategy(
    ACO,
    aco_mm_price_strat,
    buy_offset=10.0,
    sell_offset=10.0,
    narrow_buy_offset=5.0,
    narrow_sell_offset=5.0,
    narrow_qty=10,
)

ipr_price_strat = SMAPricingStrategy(
    IPR, window_size=10, child=Level2PricingStrategy(IPR, max_age_ticks=10)
)

BuyAndHoldStrategy(
    IPR,
    ipr_price_strat,
    buy_edge=1.0,
    sell_ladder=[
        (5.0, 7),
        # (6.0, 6),
        (8.0, 5),
        (10.0, 10),
        (25.0, 60),
    ],
    passive_order_cap=6,
    initial_delta=2,
    pennying=True,
)
