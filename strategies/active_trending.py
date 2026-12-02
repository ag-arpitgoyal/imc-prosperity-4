from datamodel import TradingState
from strategies.market_making import MarketMakingStrategy, PricingStrategy


class ActiveTrendingStrategy(MarketMakingStrategy):
    """
    A specialized Market Making strategy designed for stable growth/trending assets.
    It calculates fair value using the provided PricingStrategy (e.g., LinearDriftStrategy).
    However, because the asset is trending, posting passive orders risks severe adverse selection
    (getting run over by the trend).

    Therefore, this strategy ONLY takes active liquidity if the market price deviates
    significantly from the projected fair value (requiring a minimum edge).
    It places NO passive resting orders.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        edge_required: float = 2.0,
        inventory_risk_aversion: float = 2.0,
        window_size: int = 10,
    ):
        # We inherit from MarketMakingStrategy to reuse the state/liquidation mechanics
        # but set spread_half to 0 since we won't use it.
        super().__init__(
            symbol,
            pricing_strategy,
            spread_half=0.0,
            inventory_risk_aversion=inventory_risk_aversion,
            window_size=window_size,
        )
        self.edge_required = edge_required

    def act(self, state: TradingState) -> None:
        fair_value = self.pricing_strategy.get_price(state)
        if fair_value is None:
            return

        order_depth = state.order_depths.get(self.symbol)

        # Safely handle empty books
        buy_orders = (
            order_depth.buy_orders
            if order_depth and order_depth.buy_orders
            else {}
        )
        sell_orders = (
            order_depth.sell_orders
            if order_depth and order_depth.sell_orders
            else {}
        )

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # Inventory Management: Skew the fair value based on current position
        inventory_skew = (position / self.limit) * self.inventory_risk_aversion
        adjusted_fair_value = fair_value - inventory_skew

        # Track position saturation for liquidation
        self.window.append(abs(position) == self.limit)
        if len(self.window) > self.window_size:
            self.window.popleft()

        soft_liquidate = (
            len(self.window) == self.window_size
            and sum(self.window) >= self.window_size / 2
            and self.window[-1]
        )
        hard_liquidate = len(self.window) == self.window_size and all(
            self.window
        )

        # 1. Active Trading (Taking Liquidity ONLY)
        for ask_price, vol in sorted(sell_orders.items()):
            # Only buy if the ask is cheaper than adjusted fair value minus our required edge
            if (
                ask_price <= adjusted_fair_value - self.edge_required
                and to_buy > 0
            ):
                qty = min(to_buy, -vol)
                if qty > 0:
                    self.buy(
                        ask_price,
                        qty,
                        "Active Trend Buy",
                    )
                    to_buy -= qty

        if to_buy > 0 and hard_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(int(fair_value), qty, "Hard Liquidation Buy")
                to_buy -= qty

        if to_buy > 0 and soft_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(int(fair_value - 2), qty, "Soft Liquidation Buy")
                to_buy -= qty

        for bid_price, vol in sorted(buy_orders.items(), reverse=True):
            # Only sell if the bid is higher than adjusted fair value plus our required edge
            if (
                bid_price >= adjusted_fair_value + self.edge_required
                and to_sell > 0
            ):
                qty = min(to_sell, vol)
                if qty > 0:
                    self.sell(
                        bid_price,
                        qty,
                        "Active Trend Sell",
                    )
                    to_sell -= qty

        if to_sell > 0 and hard_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(int(fair_value), qty, "Hard Liquidation Sell")
                to_sell -= qty

        if to_sell > 0 and soft_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(int(fair_value + 2), qty, "Soft Liquidation Sell")
                to_sell -= qty

        # 2. NO Passive Quoting
        # By completely omitting the passive block from the parent class,
        # we guarantee we never leave resting orders that can get run over by the trend!
