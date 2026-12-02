import math
from datamodel import TradingState, Order
from strategies.strategy import Strategy, JSON, PricingStrategy


class WeightedEnsembleStrategy(Strategy):
    """
    Runs multiple strategies independently and scales their resulting order volumes
    by a provided weight. For example, if strat A wants to buy 10 and has weight 0.5,
    it buys 5. Orders at the exact same price are aggregated into a single order.
    """

    def __init__(
        self,
        symbol: str,
        limit: int,
        strategies_and_weights: list[tuple[Strategy, float]],
    ):
        super().__init__(symbol, limit)
        self.strategies_and_weights = strategies_and_weights

    def act(self, state: TradingState) -> None:
        pass  # We override run() directly instead

    def run(self, state: TradingState) -> list[Order]:
        self.orders = []
        raw_orders = []

        for strat, weight in self.strategies_and_weights:
            # Get the proposed orders from the sub-strategy
            strat_orders = strat.run(state)

            for order in strat_orders:
                # Scale the quantity and floor it
                scaled_qty = math.floor(abs(order.quantity) * weight)
                if order.quantity < 0:
                    scaled_qty = -scaled_qty

                if scaled_qty != 0:
                    raw_orders.append(
                        Order(order.symbol, order.price, scaled_qty)
                    )

        # Aggregate orders at the same price to avoid sending multiple orders at once
        price_to_qty = {}
        for order in raw_orders:
            price_to_qty[order.price] = (
                price_to_qty.get(order.price, 0) + order.quantity
            )

        for price, qty in price_to_qty.items():
            if qty != 0:
                self.orders.append(Order(self.symbol, price, qty))

        return self.orders

    def save(self) -> JSON:
        return [strat.save() for strat, _ in self.strategies_and_weights]

    def load(self, data: JSON) -> None:
        if isinstance(data, list) and len(data) == len(
            self.strategies_and_weights
        ):
            for (strat, _), state_data in zip(
                self.strategies_and_weights, data
            ):
                strat.load(state_data)


class FallbackEnsembleStrategy(Strategy):
    """
    Executes the first strategy in the list that produces orders.
    Useful for prioritizing high-conviction, specialized strategies (like Arbitrage or News Trading)
    over low-conviction fallback strategies (like passive Market Making).
    """

    def __init__(self, symbol: str, strategies: list[Strategy]):
        super().__init__(symbol)
        self.strategies = strategies

    def act(self, state: TradingState) -> None:
        pass

    def run(self, state: TradingState) -> list[Order]:
        self.orders = []

        for strat in self.strategies:
            strat_orders = strat.run(state)
            if strat_orders:
                self.orders = strat_orders

            if not strat.to_call_next():
                break  # The strategy signaled to suppress further fallbacks

        return self.orders

    def save(self) -> JSON:
        return [strat.save() for strat in self.strategies]

    def load(self, data: JSON) -> None:
        if isinstance(data, list) and len(data) == len(self.strategies):
            for strat, state_data in zip(self.strategies, data):
                strat.load(state_data)


class EnsembledPricingStrategy(PricingStrategy):
    """
    Combines multiple PricingStrategies by averaging their estimated fair values
    based on provided weights. This single ensembled price can then be fed
    into a standard MarketMakingStrategy.
    """

    def __init__(
        self,
        symbol: str,
        pricers_and_weights: list[tuple[PricingStrategy, float]],
    ):
        super().__init__(symbol)
        self.pricers_and_weights = pricers_and_weights

    def get_price(self, state: TradingState) -> float | None:
        total_price = 0.0
        total_weight = 0.0

        for pricer, weight in self.pricers_and_weights:
            price = pricer.get_price(state)
            if price is not None:
                total_price += price * weight
                total_weight += weight

        if total_weight > 0:
            return total_price / total_weight
        return None

    def save(self) -> JSON:
        return [pricer.save() for pricer, _ in self.pricers_and_weights]

    def load(self, data: JSON) -> None:
        if isinstance(data, list) and len(data) == len(
            self.pricers_and_weights
        ):
            for (pricer, _), state_data in zip(self.pricers_and_weights, data):
                pricer.load(state_data)
