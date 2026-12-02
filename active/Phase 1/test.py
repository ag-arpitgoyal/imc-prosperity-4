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
    MarketMakingStrategy,
)
from strategies.mean_reversion import MeanReversionStrategy
from strategies.micro_trend import MicroTrendStrategy
from strategies.institutional_momentum import InstitutionalMomentumStrategy
from strategies.obi_skewed_mm import OBISkewedMarketMakingStrategy
from strategies.orderbook_imbalance import OrderbookImbalanceStrategy
from strategies.pairs_trading import PairsTradingStrategy
from strategies.smart_bounds import SmartBoundsStrategy
from strategies.strategy import PricingStrategy, Strategy
from strategies.trader import Trader
from strategies.trend_following import TrendFollowingStrategy
from strategies.priced_probe import PricedProbeStrategy
from strategies.vwap import VWAPReversionStrategy
from strategies.z_score import ZScoreStrategy

# 1. Define global position limits ONCE
ACO = "ASH_COATED_OSMIUM"
IPR = "INTARIAN_PEPPER_ROOT"
limits[ACO] = 80
limits[IPR] = 80
# Add other limits here...

aco_price_strat = SMAPricingStrategy(
    ACO, window_size=4, child=MidPriceWorstStrategy(ACO)
)


# LiquidityProbeStrategy(ACO, offset=5)
# PricedProbeStrategy(
#     ACO,
#     side="sell",
#     pricing_strategy=SMAPricingStrategy(
#         ACO, window_size=4, child=MidPriceWorstStrategy(ACO)
#     ),
#     qty=160,
#     activation_timestamp=40000,
# )
# MicroTrendStrategy(
#     ACO,
#     pricing_strategy=aco_price_strat,
#     trend_threshold=1.5,
#     trend_window=100,
#     spread_half=1.0,
#     sweep_offset=0.0,
# )
# InstitutionalMomentumStrategy(
#     ACO,
#     pricing_strategy=aco_price_strat,
#     whale_threshold=1,
#     follow_offset=1.0,
# )

# CarpetStrategy(ACO, pricing_strategy=MidPriceStrategy(ACO), range_limit=1000, volume=1)
# LiquidityProbeStrategy(IPR, offset=4)
# 2. Initialize your strategies here
# Because of the updated Strategy.__init__, they will automatically
# add themselves to the global `strategies` dictionary!

# Example: BasicBoundsStrategy(symbol="AMETHYSTS", ...)
