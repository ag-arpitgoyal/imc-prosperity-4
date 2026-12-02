import json

from datamodel import TradingState, Order, Symbol
from strategies.logger import Logger
from strategies.strategy import limits, Strategy
from strategies.active_trending import ActiveTrendingStrategy
from strategies.basic import BasicBoundsStrategy
from strategies.buy_and_hold import BuyAndHoldStrategy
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
    MarketMakingStrategy,
)
from strategies.mean_reversion import MeanReversionStrategy
from strategies.micro_trend import MicroTrendStrategy
from strategies.obi_skewed_mm import OBISkewedMarketMakingStrategy
from strategies.orderbook_imbalance import OrderbookImbalanceStrategy
from strategies.pairs_trading import PairsTradingStrategy
from strategies.trend_following import TrendFollowingStrategy
from strategies.vwap import VWAPReversionStrategy
from strategies.z_score import ZScoreStrategy

strategies = {}
logger = Logger()


class UnImplementedException(Exception):
    message = "NOT IMPLEMENTED"


ACO = "ASH_COATED_OSMIUM"
IPR = "INTARIAN_PEPPER_ROOT"


false = False
true = True


class Trader:
    def __init__(self) -> None:

        limits[ACO] = 80
        limits[IPR] = 80

        # Not needed, quite simple product
        # strategies[ACO] = MarketMakingStrategy(
        #     ACO,
        #     SMAPricingStrategy(ACO, limits[ACO], window_size=25),
        # )
        # strategies[ACO] = MeanReversionStrategy(
        #     ACO, window_size=10, threshold_std_dev=1.0
        # )
        # strategies[ACO] = OrderbookImbalanceStrategy(ACO)
        # strategies[ACO] = VWAPReversionStrategy(ACO)
        # strategies[ACO] = ZScoreStrategy(ACO, window_size=20)
        # strategies[ACO] = OBISkewedMarketMakingStrategy(
        #     ACO, window_size=20
        # )

        # aco_price_child = MicropriceStrategy(ACO)
        aco_price_child = Level2PricingStrategy(ACO, max_age_ticks=30)
        aco_price_strat = SMAPricingStrategy(
            ACO, window_size=20, child=aco_price_child
        )
        # aco_price_strat = FixedPriceStrategy(ACO, 10000)

        # BEST YET, alpha 0.015 micro child 10 narrow_qty
        # aco_price_strat = EMAPricingStrategy(
        #     ACO, alpha=0.01, child=VolumeWeightedPricingStrategy(ACO)
        # )

        # aco_price_strat = EMAPricingStrategy(
        #     ACO, alpha=0.012, child=aco_price_child
        # )
        # aco_price_strat = Level2PricingStrategy(ACO, max_age_ticks=15)

        # aco_price_strat = MicropriceStrategy(ACO)

        aco_trend_strat = SMAPricingStrategy(
            ACO, window_size=200, child=aco_price_child
        )

        # Separate pricing chain for MM to avoid double-updating shared state
        aco_mm_price_child = Level2PricingStrategy(ACO, max_age_ticks=30)
        aco_mm_price_strat = SMAPricingStrategy(
            ACO, window_size=20, child=aco_mm_price_child
        )

        # if False:
        if false:
            BasicBoundsStrategy(
                ACO,
                aco_mm_price_strat,
                buy_offset=2,
                sell_offset=2,
            )

        # ipr_pricing_strat = LinearDriftStrategy(IPR, 1000 / 1000)
        # ipr_pricing_strat = SMAPricingStrategy(IPR, window_size=1)
        # ipr_pricing_strat = MicropriceStrategy(IPR)

        # strategies[IPR] = MarketMakingStrategy(IPR, ipr_pricing_strat)

        # ipr_price_strat = MidPriceStrategy(IPR)
        # ipr_price_strat = MidPriceWorstStrategy(IPR)
        # ipr_price_strat = LinearDriftStrategy(IPR, 1000 / 1_000_000)
        # ipr_price_strat = SMAPricingStrategy(IPR, window_size=20)
        ipr_price_strat = Level2PricingStrategy(IPR, max_age_ticks=10)
        # ipr_price_strat = EMAPricingStrategy(IPR, alpha=0.05)
        # ipr_price_strat = MicropriceStrategy(IPR)
        # ipr_price_strat = VolumeWeightedPricingStrategy(IPR)

        if true:
            BuyAndHoldStrategy(
                IPR,
                ipr_price_strat,
                buy_edge=1.0,
                sell_ladder=[
                    # (3.0, 3),
                    # (4.0, 4),
                    (5.0, 5),
                    (8.0, 5),
                    (10.0, 10),
                    (25.0, 15),
                ],
                # sell_offset=1005,
                # trade_qty=3,
                # edge_required=1.0,
            )

        # strategies[IPR] = FallbackEnsembleStrategy(IPR, [strat_0, strat_1])
        # strategies[IPR] = strat_0

        # DebugBuyStrategy(ACO)
        # DebugBuyStrategy(IPR)

        # LiquidityProbeStrategy(ACO, side="sell")
        # LiquidityProbeStrategy(IPR, side="sell")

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
                strategy.load(old_data[symbol])
            if symbol in state.order_depths:
                orders[symbol] = strategy.run(state)
            new_data[symbol] = strategy.save()

        trader_data = json.dumps(new_data, separators=(",", ":"))
        # logger.print(f"{orders=}")
        # logger.print(f"{trader_data=}")
        logger.flush(state, orders, conversions, trader_data)
        return orders, conversions, trader_data
