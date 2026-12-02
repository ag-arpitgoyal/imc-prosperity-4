import json
from datamodel import Symbol, TradingState, Order
from strategies.strategy import limits, strategies, logger
from strategies.active_trending import ActiveTrendingStrategy
from strategies.basic import BasicBoundsStrategy
from strategies.buy_and_hold import BuyAndHoldStrategy
from strategies.carpet import CarpetStrategy
from strategies.debug import DebugBuyStrategy
from strategies.empty_book_probe import EmptyBookProbeStrategy
from strategies.ensemble import (
    WeightedEnsembleStrategy,
    FallbackEnsembleStrategy,
    EnsembledPricingStrategy,
)
from strategies.institutional_momentum import InstitutionalMomentumStrategy
from strategies.liquidity_probe import (
    LiquidityProbeStrategy,
    AbsoluteLiquidityProbeStrategy,
    FairValueLiquidityProbeStrategy,
)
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
    FullBookOBIPricingStrategy,
    BlendedAnchorPricingStrategy,
    MarketMakingStrategy,
)
from strategies.mean_reversion import MeanReversionStrategy
from strategies.micro_trend import MicroTrendStrategy
from strategies.obi_skewed_mm import OBISkewedMarketMakingStrategy
from strategies.orderbook_imbalance import OrderbookImbalanceStrategy
from strategies.pairs_trading import PairsTradingStrategy
from strategies.priced_probe import PricedProbeStrategy
from strategies.smart_bounds import SmartBoundsStrategy
from strategies.strategy import PricingStrategy, Strategy
from strategies.trader import Trader
from strategies.trend_following import TrendFollowingStrategy
from strategies.vwap import VWAPReversionStrategy
from strategies.z_score import ZScoreStrategy
from strategies.options_mm import OptionsMMStrategy, VEDeltaHedgeStrategy

HP = "HYDROGEL_PACK"
VE = "VELVETFRUIT_EXTRACT"
VEV_40 = "VEV_4000"
VEV_45 = "VEV_4500"
VEV_50 = "VEV_5000"
VEV_51 = "VEV_5100"
VEV_52 = "VEV_5200"
VEV_53 = "VEV_5300"
VEV_54 = "VEV_5400"
VEV_55 = "VEV_5500"
VEV_60 = "VEV_6000"
VEV_65 = "VEV_6500"


class Trader:
    def __init__(self) -> None:
        # 1. Define global position limits

        limits[HP] = 200
        limits[VE] = 200

        limits[VEV_40] = 300
        limits[VEV_45] = 300
        limits[VEV_50] = 300
        limits[VEV_51] = 300
        limits[VEV_52] = 300
        limits[VEV_53] = 300
        limits[VEV_54] = 300
        limits[VEV_55] = 300
        limits[VEV_60] = 300
        limits[VEV_65] = 300

        # 2. Initialize your strategies here
        # They will automatically register themselves in the global `strategies` dict.

        # ── Options market making (near-ATM strikes, BS fair value at 20% vol) ──
        # Deeper ITM: very liquid, highest delta sensitivity → larger size
        OptionsMMStrategy(VEV_50, strike=5000, spread_half=2, max_pos=100)
        OptionsMMStrategy(VEV_51, strike=5100, spread_half=2, max_pos=100)
        OptionsMMStrategy(VEV_52, strike=5200, spread_half=2, max_pos=75)
        # ATM: balanced risk/reward
        OptionsMMStrategy(VEV_53, strike=5300, spread_half=2, max_pos=60)
        # OTM: wider spread, smaller size to limit directional exposure
        OptionsMMStrategy(VEV_54, strike=5400, spread_half=3, max_pos=40)
        # Far OTM: market is 1-tick wide, use tight spread to stay competitive
        OptionsMMStrategy(VEV_55, strike=5500, spread_half=1, max_pos=40)

        # ── Underlying: passive market making for spread capture ───────────────
        ve_fv = MidPriceStrategy(VE)
        MarketMakingStrategy(VE, pricing_strategy=ve_fv, spread_half=3.0,
                             inventory_risk_aversion=1.0, window_size=20)

        # ── HYDROGEL_PACK: market making around mid price ──────────────────────
        hp_fv = MidPriceStrategy(HP)
        MarketMakingStrategy(HP, pricing_strategy=hp_fv, spread_half=6.0,
                             inventory_risk_aversion=2.0, window_size=20)

        self.strategies = strategies

    def run(
        self, state: TradingState
    ) -> tuple[dict[Symbol, list[Order]], int, str]:
        # Load previous internal state (e.g. SMA histories) from traderData
        if state.traderData:
            try:
                saved_data = json.loads(state.traderData)
                for symbol, strat_state in saved_data.items():
                    if symbol in self.strategies:
                        self.strategies[symbol].load(strat_state)
            except Exception as e:
                logger.print(f"Error loading traderData: {e}")

        orders: dict[Symbol, list[Order]] = {}

        # Execute each initialized strategy
        for symbol, strategy in self.strategies.items():
            strat_orders = strategy.run(state)
            if strat_orders:
                orders[symbol] = strat_orders

        # Save all internal histories back to traderData
        trader_data_dict = {}
        for symbol, strategy in self.strategies.items():
            strat_state = strategy.save()
            if strat_state is not None:
                trader_data_dict[symbol] = strat_state

        trader_data = json.dumps(trader_data_dict)
        conversions = 0

        # Flush the logs for the visualizer
        logger.flush(state, orders, conversions, trader_data)

        return orders, conversions, trader_data
