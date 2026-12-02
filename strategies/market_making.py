import math
from collections import deque
from datamodel import TradingState
from strategies.strategy import Strategy, PricingStrategy, JSON


class MidPriceStrategy(PricingStrategy):
    """
    Calculates fair value simply as the average of the best bid and best ask.
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        return (best_bid + best_ask) / 2.0


class MidPriceWorstStrategy(PricingStrategy):
    """
    Calculates fair value simply as the average of the best bid and best ask.
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        worst_bid = min(order_depth.buy_orders.keys())
        worst_ask = max(order_depth.sell_orders.keys())
        return (worst_bid + worst_ask) / 2.0


class SMAPricingStrategy(PricingStrategy):
    """
    Calculates fair value as the Simple Moving Average (SMA) of an underlying pricing strategy.
    If no child strategy is provided, it defaults to taking the SMA of the mid-price.
    """

    def __init__(
        self,
        symbol: str,
        child: PricingStrategy | None = None,
        window_size: int = 20,
    ):
        super().__init__(symbol)
        self.child = child
        self.window_size = window_size
        self.history = deque(maxlen=window_size)

    def get_price(self, state: TradingState) -> float | None:
        price = None
        if self.child:
            price = self.child.get_price(state)
        else:
            order_depth = state.order_depths.get(self.symbol)
            if (
                order_depth
                and order_depth.buy_orders
                and order_depth.sell_orders
            ):
                best_bid = max(order_depth.buy_orders.keys())
                best_ask = min(order_depth.sell_orders.keys())
                price = (best_bid + best_ask) / 2.0

        if price is not None:
            self.history.append(price)

        if self.history:
            return sum(self.history) / len(self.history)
        return None

    def save(self) -> JSON:
        return {
            "history": list(self.history),
            "child_data": self.child.save() if self.child else None,
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "history" in data and isinstance(data["history"], list):
                self.history = deque(data["history"], maxlen=self.window_size)
            if "child_data" in data and self.child:
                self.child.load(data["child_data"])


class EMAPricingStrategy(PricingStrategy):
    """
    Calculates fair value as the Exponential Moving Average (EMA) of an underlying pricing strategy.
    More responsive to recent price changes than the Simple Moving Average (SMA).
    If no child strategy is provided, it defaults to taking the EMA of the mid-price.
    """

    def __init__(
        self,
        symbol: str,
        child: PricingStrategy | None = None,
        alpha: float = 0.1,
    ):
        super().__init__(symbol)
        self.child = child
        self.alpha = alpha
        self.ema: float | None = None

    def get_price(self, state: TradingState) -> float | None:
        price = None
        if self.child:
            price = self.child.get_price(state)
        else:
            order_depth = state.order_depths.get(self.symbol)
            if (
                order_depth
                and order_depth.buy_orders
                and order_depth.sell_orders
            ):
                best_bid = max(order_depth.buy_orders.keys())
                best_ask = min(order_depth.sell_orders.keys())
                price = (best_bid + best_ask) / 2.0

        if price is not None:
            if self.ema is None:
                self.ema = price
            else:
                self.ema = (self.alpha * price) + ((1 - self.alpha) * self.ema)

        return self.ema

    def save(self) -> JSON:
        return {
            "ema": self.ema,
            "child_data": self.child.save() if self.child else None,
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "ema" in data and isinstance(data["ema"], (float, int)):
                self.ema = float(data["ema"])
            if "child_data" in data and self.child:
                self.child.load(data["child_data"])


class FixedPriceStrategy(PricingStrategy):
    def __init__(self, symbol: str, price: int):
        self.price = price

    def get_price(self, _: TradingState):
        return self.price

    def save(self) -> JSON:
        return self.price

    def load(self, data: JSON):
        if isinstance(data, (float, int)):
            self.price = round(data)


class MicropriceStrategy(PricingStrategy):
    """
    Calculates fair value weighted by the volume at the best bid and best ask.
    Leans fair value away from the side with more volume (orderbook imbalance).
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())

        bid_vol = order_depth.buy_orders[best_bid]
        ask_vol = -order_depth.sell_orders[
            best_ask
        ]  # Sell orders have negative volume
        total_vol = bid_vol + ask_vol

        if total_vol > 0:
            return (best_bid * ask_vol + best_ask * bid_vol) / total_vol
        return (best_bid + best_ask) / 2.0


class Level2PricingStrategy(PricingStrategy):
    """
    Calculates fair value using the second level of the orderbook (bid_2 and ask_2).
    This is useful for assets where the second level provides a more stable or
    'true' estimation of the underlying value. It remembers the last valid fair
    value for a configurable period if the second level becomes temporarily missing.
    """

    def __init__(self, symbol: str, max_age_ticks: int = 15):
        super().__init__(symbol)
        self.max_age_timestamps = max_age_ticks * 100
        self.last_fv: float | None = None
        self.last_seen_time: int = -1

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if order_depth:
            buy_prices = sorted(order_depth.buy_orders.keys(), reverse=True)
            sell_prices = sorted(order_depth.sell_orders.keys())

            # Check if we have at least 2 levels on both sides
            if len(buy_prices) >= 2 and len(sell_prices) >= 2:
                bid_2 = buy_prices[1]
                ask_2 = sell_prices[1]
                current_fv = (bid_2 + ask_2) / 2.0

                self.last_fv = current_fv
                self.last_seen_time = state.timestamp
                return current_fv

        # If Level 2 is missing, fall back to our cached 'stable' price if it's not too old
        if self.last_fv is not None:
            if (
                state.timestamp - self.last_seen_time
                <= self.max_age_timestamps
            ):
                return self.last_fv

        return None

    def save(self) -> JSON:
        return {"fv": self.last_fv, "time": self.last_seen_time}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            self.last_fv = data.get("fv")
            self.last_seen_time = data.get("time", -1)


class VolumeWeightedPricingStrategy(PricingStrategy):
    """
    Calculates fair value weighted by the volume at each bid and ask.
    Leans fair value away from the side with more volume (orderbook imbalance).
    """

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        p_sum = 0
        q_sum = 0

        for bid_price, qty in order_depth.buy_orders.items():
            p_sum += qty * bid_price
            q_sum += qty

        for ask_price, qty in order_depth.sell_orders.items():
            qty = -qty
            p_sum += qty * ask_price
            q_sum += qty

        if q_sum == 0:
            return None
        return p_sum / q_sum


class LinearDriftStrategy(PricingStrategy):
    """
    Calculates fair value assuming a steady linear appreciation (or depreciation) over time.
    Requires a known drift rate per timestamp unit. The strategy estimates the base price (at t=0)
    using an Exponential Moving Average (EMA) of the drift-adjusted observed mid-prices, allowing
    it to adapt to intraday shifts rather than relying solely on the first observation.
    """

    def __init__(
        self,
        symbol: str,
        drift_per_timestamp: float,
        alpha: float = 0.05,
    ):
        super().__init__(symbol)
        self.drift_per_timestamp = drift_per_timestamp
        self.alpha = alpha
        self.base_price_ema: float | None = None

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            if self.base_price_ema is not None:
                return self.base_price_ema + (
                    self.drift_per_timestamp * state.timestamp
                )
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        current_mid = (best_bid + best_ask) / 2.0

        # Calculate the implied base price at t=0 for this observation
        implied_base_price = current_mid - (
            self.drift_per_timestamp * state.timestamp
        )

        if self.base_price_ema is None:
            self.base_price_ema = implied_base_price
        else:
            # Update the EMA of the base price
            self.base_price_ema = (self.alpha * implied_base_price) + (
                (1 - self.alpha) * self.base_price_ema
            )

        return self.base_price_ema + (
            self.drift_per_timestamp * state.timestamp
        )

    def save(self) -> JSON:
        return self.base_price_ema

    def load(self, data: JSON) -> None:
        if isinstance(data, (float, int)):
            self.base_price_ema = float(data)


class FullBookOBIPricingStrategy(PricingStrategy):
    """
    Forecasts a few ticks of forward mid change from the full L1+L2+L3 order
    book imbalance. Returns ``mid + alpha * forecast``.

    Empirical conditional expectation E[d_mid_5 | full_book_OBI bucket] for
    ASH_COATED_OSMIUM (n ~ 30k):

        OBI in (-1.0, -0.5]  -> -3.2  (extreme sell pressure -> momentum DOWN)
        OBI in (-0.5, -0.2]  -> +0.5  (modest)
        OBI in (-0.2, -0.05] -> +1.3  (modest sell flow tends to MEAN REVERT up)
        OBI in (-0.05, 0.05] ->  0.0
        OBI in (+0.05, +0.2] -> -1.3  (modest buy flow MEAN REVERTS down)
        OBI in (+0.2, +0.5]  -> -0.2
        OBI in (+0.5, +1.0]  -> +3.4  (extreme buy pressure -> momentum UP)

    Net: noise OBI is contrarian, extreme OBI is momentum -- a classic
    informed-vs-uninformed flow split. Fair value = mid + alpha * forecast.
    """

    _BUCKETS = (
        (-0.50, -3.2),
        (-0.20, +0.5),
        (-0.05, +1.3),
        (+0.05, +0.0),
        (+0.20, -1.3),
        (+0.50, -0.2),
        (+1.01, +3.4),
    )

    def __init__(self, symbol: str, alpha: float = 1.0):
        super().__init__(symbol)
        self.alpha = float(alpha)

    @classmethod
    def _forecast(cls, obi: float) -> float:
        for upper, fwd in cls._BUCKETS:
            if obi <= upper:
                return fwd
        return 0.0

    def get_price(self, state: TradingState) -> float | None:
        order_depth = state.order_depths.get(self.symbol)
        if (
            not order_depth
            or not order_depth.buy_orders
            or not order_depth.sell_orders
        ):
            return None

        best_bid = max(order_depth.buy_orders.keys())
        best_ask = min(order_depth.sell_orders.keys())
        mid = (best_bid + best_ask) / 2.0

        bid_total = sum(abs(v) for v in order_depth.buy_orders.values())
        ask_total = sum(abs(v) for v in order_depth.sell_orders.values())
        if bid_total + ask_total == 0:
            return mid

        obi = (bid_total - ask_total) / (bid_total + ask_total)
        return mid + self.alpha * self._forecast(obi)


class BlendedAnchorPricingStrategy(PricingStrategy):
    """
    Blends a hard anchor price (e.g. the structural mean of a stationary asset)
    with an adaptive child pricing strategy. The anchor weight pulls the fair
    value towards the long-run mean, while the child weight lets it follow
    short-term flow.
    """

    def __init__(
        self,
        symbol: str,
        anchor_price: float,
        child: PricingStrategy,
        anchor_weight: float = 0.7,
    ):
        super().__init__(symbol)
        self.anchor_price = float(anchor_price)
        self.child = child
        self.anchor_weight = float(anchor_weight)

    def get_price(self, state: TradingState) -> float | None:
        child_price = self.child.get_price(state)
        if child_price is None:
            return self.anchor_price
        w = self.anchor_weight
        return w * self.anchor_price + (1.0 - w) * child_price

    def save(self) -> JSON:
        return {"child_data": self.child.save()}

    def load(self, data: JSON) -> None:
        if isinstance(data, dict) and "child_data" in data:
            self.child.load(data["child_data"])


class MarketMakingStrategy(Strategy):
    """
    A Market Making Strategy that provides liquidity by quoting passive buy and sell orders
    around a dynamically calculated fair value. It also actively takes liquidity if the
    orderbook crosses its adjusted fair value.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy,
        spread_half: float = 1.0,
        inventory_risk_aversion: float = 2.0,
        window_size: int = 10,
    ):
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.spread_half = spread_half
        self.inventory_risk_aversion = inventory_risk_aversion
        self.window_size = window_size
        self.window = deque()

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

        best_bid = max(buy_orders.keys()) if buy_orders else None
        best_ask = min(sell_orders.keys()) if sell_orders else None

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # Inventory Management: Adjust fair value based on current position.
        # If position > 0 (long), skew fair value downwards to encourage selling and discourage buying.
        # If position < 0 (short), skew fair value upwards to encourage buying and discourage selling.
        inventory_skew = (position / self.limit) * self.inventory_risk_aversion
        adjusted_fair_value = fair_value - inventory_skew

        target_buy_price = round(adjusted_fair_value - self.spread_half)
        target_sell_price = round(adjusted_fair_value + self.spread_half)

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

        # 1. Active Trading (Taking Liquidity)
        # Check if we can profitably cross the spread based on our adjusted fair value.
        for ask_price, vol in sorted(sell_orders.items()):
            if ask_price < adjusted_fair_value and to_buy > 0:
                qty = min(to_buy, -vol)
                if qty > 0:
                    self.buy(ask_price, qty, "Active Buy Undervalued")
                    to_buy -= qty

        if to_buy > 0 and hard_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(int(adjusted_fair_value), qty, "Hard Liquidation Buy")
                to_buy -= qty

        if to_buy > 0 and soft_liquidate:
            qty = to_buy // 2
            if qty > 0:
                self.buy(
                    int(adjusted_fair_value - 2), qty, "Soft Liquidation Buy"
                )
                to_buy -= qty

        for bid_price, vol in sorted(buy_orders.items(), reverse=True):
            if bid_price > adjusted_fair_value and to_sell > 0:
                qty = min(to_sell, vol)
                if qty > 0:
                    self.sell(bid_price, qty, "Active Sell Overvalued")
                    to_sell -= qty

        if to_sell > 0 and hard_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(
                    int(adjusted_fair_value), qty, "Hard Liquidation Sell"
                )
                to_sell -= qty

        if to_sell > 0 and soft_liquidate:
            qty = to_sell // 2
            if qty > 0:
                self.sell(
                    int(adjusted_fair_value + 2), qty, "Soft Liquidation Sell"
                )
                to_sell -= qty

        # 2. Passive Market Making (Providing Liquidity)
        # Place remaining limit orders around the adjusted fair value.
        if to_buy > 0:
            buy_price = math.floor(target_buy_price)
            # Ensure we don't accidentally cross the spread passively with our quotes
            if best_ask is not None:
                buy_price = min(buy_price, best_ask - 1)
            self.buy(buy_price, to_buy, "Passive Market Making Buy")

        if to_sell > 0:
            sell_price = math.ceil(target_sell_price)
            # Ensure we don't accidentally cross the spread passively with our quotes
            if best_bid is not None:
                sell_price = max(sell_price, best_bid + 1)
            self.sell(sell_price, to_sell, "Passive Market Making Sell")

    def save(self) -> JSON:
        return {
            "pricing_data": self.pricing_strategy.save(),
            "window": list(self.window),
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "pricing_data" in data:
                self.pricing_strategy.load(data["pricing_data"])
            if "window" in data and isinstance(data["window"], list):
                self.window = deque(data["window"], maxlen=self.window_size)
