from datamodel import TradingState, Order
from abc import abstractmethod
from strategies.logger import Logger
import json
from typing import TypeAlias

JSON: TypeAlias = (
    dict[str, "JSON"] | list["JSON"] | str | int | float | bool | None
)

logger = Logger()

limits: dict[str, int] = {}
strategies: dict = {}


class UnImplementedException(Exception):
    message = "NOT IMPLEMENTED"


class PricingStrategy:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.limit = limits.get(symbol, 0)

    @abstractmethod
    def get_price(self, state: TradingState) -> float | None:
        raise NotImplementedError()

    def save(self) -> JSON:
        return None

    def load(self, data: JSON) -> None:
        pass


class SignalStrategy:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.limit = limits.get(symbol, 0)

    @abstractmethod
    def get_signal(self, state: TradingState) -> float | None:
        """
        Returns a signal value. Typically > 0 indicates long, < 0 indicates short, and 0 is neutral.
        """
        raise NotImplementedError()

    def save(self) -> JSON:
        return None

    def load(self, data: JSON) -> None:
        pass


class Strategy:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.limit = limits[symbol]
        self.orders: list[Order] = []
        strategies[symbol] = self
        self.id = None

    @abstractmethod
    def act(self, state: TradingState) -> None:
        raise NotImplementedError()

    def to_call_next(self) -> bool:
        """
        Used by Ensemble strategies. If True, the ensemble may evaluate the next strategy.
        By default, it returns True if no orders were placed, allowing a fallback strategy to run.
        """
        return len(self.orders) == 0

    def run(self, state: TradingState) -> list[Order]:
        self.orders = []
        self.act(state)
        return self.orders

    def log(self, type_: str, id: str, summary: str, desc: str):
        to_log = {}
        to_log["type"] = type_
        to_log["product"] = self.symbol
        if id is not None and len(id) > 0:
            to_log["id"] = id
        to_log["summary"] = summary or ""
        to_log["desc"] = desc or ""
        logger.print(json.dumps(to_log))

    def log_trade(self, side: str, qty: int, price: int, tag: str) -> None:
        self.log(side, self.id, f"{qty}@{price}", tag)

    def buy(self, price: int, quantity: int, tag: str = "") -> None:
        self.log_trade("BUY", quantity, price, tag)
        self.orders.append(Order(self.symbol, price, quantity))

    def sell(self, price: int, quantity: int, tag: str = "") -> None:
        self.log_trade("SELL", quantity, price, tag)
        self.orders.append(Order(self.symbol, price, -quantity))

    def save(self) -> JSON:
        return None

    def load(self, data: JSON) -> None:
        pass
