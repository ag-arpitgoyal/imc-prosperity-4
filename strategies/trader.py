import json
from datamodel import TradingState, Order, Symbol
from strategies.strategy import limits, strategies, logger


class Trader:
    """
    A default Trader class that automatically runs all strategies registered in the
    global `strategies` dictionary.

    It handles loading and saving state (traderData) for all strategies,
    gathering their orders, and flushing the logs to the visualizer.
    """

    def __init__(self) -> None:
        self.strategies = strategies

    def run(
        self, state: TradingState
    ) -> tuple[dict[Symbol, list[Order]], int, str]:
        # Load previous internal state (e.g. SMA histories, saved Z-Scores) from traderData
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

        # Save all the internal histories back to traderData to persist to the next tick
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
