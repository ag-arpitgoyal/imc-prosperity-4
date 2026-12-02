import json
from datamodel import Symbol, TradingState, Order
from strategies.strategy import limits, strategies, logger, SignalStrategy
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
from strategies.options_mm import OptionsMMStrategy, VEDeltaHedgeStrategy
from strategies.orderbook_imbalance import OrderbookImbalanceStrategy
from strategies.pairs_trading import PairsTradingStrategy
from strategies.priced_probe import PricedProbeStrategy
from strategies.smart_bounds import SmartBoundsStrategy
from strategies.strategy import PricingStrategy, Strategy
from strategies.trader import Trader
from strategies.vwap import VWAPReversionStrategy
from strategies.z_score import ZScoreStrategy
from strategies.trend_signal import TrendSignalStrategy
from strategies.signal_execution import SignalExecutionStrategy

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

        # TrendFollowingStrategy(HP, fast_alpha=0.7, slow_alpha=0.1)
        # ActiveTrendingStrategy(
        #     HP,
        #     pricing_strategy=MidPriceWorstStrategy(HP),
        #     edge_required=0.4,
        #     inventory_risk_aversion=5.0,
        #     window_size=10,
        # )

        # sig = TrendSignalStrategy(
        #     HP,
        #     pricing_strategy=MidPriceWorstStrategy(HP),
        #     fast_alpha=0.1,
        #     slow_alpha=0.02,
        # )

        # SignalExecutionStrategy(
        #     HP,
        #     signal_strategy=sig,
        #     pricing_strategy=MidPriceWorstStrategy(HP),
        #     offset=6,
        #     max_signal=1.0,
        # )

        # FairValueLiquidityProbeStrategy(
        #     symbol=HP,
        #     side="buy",
        #     offset=10,
        #     pricing_strategy=MidPriceWorstStrategy(HP),
        # )

        LiquidityProbeStrategy(HP, "buy", 10)

        # EmptyBookProbeStrategy(HP, 0, 11000)

        # 2. Initialize your strategies here
        # They will automatically register themselves in the global `strategies` dict.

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
