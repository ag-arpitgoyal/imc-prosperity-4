import sys
from contextlib import redirect_stdout
from io import StringIO

from tqdm import tqdm


class _Tee:
    """Write to both a StringIO buffer and the real stdout."""

    def __init__(self, buffer: StringIO):
        self._buffer = buffer
        self._stdout = sys.stdout

    def write(self, data):
        self._buffer.write(data)
        self._stdout.write(data)
        return len(data)

    def flush(self):
        self._buffer.flush()
        self._stdout.flush()

from prosperity4bt.constants import LIMITS
from prosperity4bt.models.test_options import TradeMatchingMode
from prosperity4bt.tools.data_reader import BackDataReader
from prosperity4bt.datamodel import TradingState, Observation, Symbol, Order, OrderDepth, Listing, ConversionObservation
from prosperity4bt.tools.log_creator import ActivityLogCreator
from prosperity4bt.models.input import BacktestData
from prosperity4bt.models.output import BacktestResult, SandboxLogRow
from prosperity4bt.tools.order_match_maker import OrderMatchMaker


class TestRunner:

    def __init__(self, trader, data_reader: BackDataReader, round: int, day: int,
                 show_progress_bar: bool = False, print_output: bool = False,
                 trade_matching_mode=TradeMatchingMode.all):
        self.trader = trader
        self.data_reader = data_reader
        self.round = round
        self.day = day
        self.show_progress_bar = show_progress_bar
        self.print_output = print_output
        self.trade_matching_mode = trade_matching_mode

    def run(self):
        data = self.data_reader.read_from_file(self.round, self.day)
        state = TradingState(
            traderData="",
            timestamp=0,
            listings={},
            order_depths={},
            own_trades={},
            market_trades={},
            position={},
            observations=Observation({}, {}),
        )
        result = BacktestResult(data.round_num, data.day_num)

        timestamps = sorted(data.prices.keys())
        timestamps_iterator = tqdm(timestamps, ascii=True) if self.show_progress_bar else timestamps

        for timestamp in timestamps_iterator:
            state = self.__initialize_trade_state(state, data, timestamp)
            orders = self.__run_trader(state, result, timestamp)
            self.__create_activity_logs(state, data, result)
            self.__enforce_limits(state, data, orders, result.sandbox_logs[-1])
            self.__match_orders(state, data, orders, result)

        return result

    def __run_trader(self, state: TradingState, result: BacktestResult, timestamp: int) -> dict[Symbol, list[Order]]:
        stdout = StringIO()

        if self.print_output:
            tee = _Tee(stdout)
            old_stdout = sys.stdout
            sys.stdout = tee
            try:
                orders, conversions, trader_data = self.trader.run(state)
            finally:
                sys.stdout = old_stdout
        else:
            with redirect_stdout(stdout):
                orders, conversions, trader_data = self.trader.run(state)

        state.traderData = trader_data

        sandbox_row = SandboxLogRow(
            timestamp=timestamp,
            sandbox_log="",
            lambda_log=stdout.getvalue().rstrip(),
        )
        result.sandbox_logs.append(sandbox_row)

        return orders

    def __initialize_trade_state(self, state: TradingState, data: BacktestData, timestamp: int) -> TradingState:
        state.timestamp = timestamp
        state.listings = {product: Listing(product, product, 1) for product in data.products}
        for product in sorted(data.products):
            order_depth = OrderDepth()
            row = data.prices[state.timestamp][product]

            for price, volume in zip(row.bid_prices, row.bid_volumes):
                order_depth.buy_orders[price] = volume

            for price, volume in zip(row.ask_prices, row.ask_volumes):
                order_depth.sell_orders[price] = -volume

            state.order_depths[product] = order_depth

        observation_row = data.observations.get(state.timestamp)
        if observation_row is None:
            state.observations = Observation({}, {})
        else:
            conversion_observation = ConversionObservation(
                bidPrice=observation_row.bidPrice,
                askPrice=observation_row.askPrice,
                transportFees=observation_row.transportFees,
                exportTariff=observation_row.exportTariff,
                importTariff=observation_row.importTariff,
                sugarPrice=observation_row.sugarPrice,
                sunlightIndex=observation_row.sunlightIndex,
            )
            state.observations = Observation(
                plainValueObservations={},
                conversionObservations={"MAGNIFICENT_MACARONS": conversion_observation},
            )

        return state

    def __create_activity_logs(self, state: TradingState, data: BacktestData, result: BacktestResult) -> None:
        log_creator = ActivityLogCreator(state, data, result.day_num)
        log = log_creator.create_log()
        result.activity_logs.extend(log)

    def __enforce_limits(self, state: TradingState, data: BacktestData,
                         orders: dict[Symbol, list[Order]], sandbox_row: SandboxLogRow) -> None:
        sandbox_log_lines = []
        for product in data.products:
            product_orders = orders.get(product, [])
            product_position = state.position.get(product, 0)

            total_long = sum(order.quantity for order in product_orders if order.quantity > 0)
            total_short = sum(abs(order.quantity) for order in product_orders if order.quantity < 0)

            if product_position + total_long > LIMITS[product] or product_position - total_short < -LIMITS[product]:
                sandbox_log_lines.append(f"Orders for product {product} exceeded limit of {LIMITS[product]} set")
                orders.pop(product)

        if len(sandbox_log_lines) > 0:
            sandbox_row.sandbox_log += "\n" + "\n".join(sandbox_log_lines)

    def __match_orders(self, state: TradingState, data: BacktestData,
                       orders: dict[Symbol, list[Order]], result: BacktestResult) -> None:
        match_maker = OrderMatchMaker(state, data, orders, self.trade_matching_mode)
        matched_trades = match_maker.match()
        result.trades.extend(matched_trades)
