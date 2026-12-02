from datamodel import TradingState
from strategies.strategy import Strategy, SignalStrategy, PricingStrategy, JSON

class SignalExecutionStrategy(Strategy):
    """
    A generic strategy that executes trades based on the output of a SignalStrategy.
    It places orders around a Fair Value (FV) with a given offset, scaling the
    traded volume proportionally to the signal's magnitude.
    """

    def __init__(
        self,
        symbol: str,
        signal_strategy: SignalStrategy,
        pricing_strategy: PricingStrategy,
        offset: int = 1,
        max_signal: float = 5.0,
    ):
        """
        :param symbol: The asset symbol.
        :param signal_strategy: The strategy that provides the signal value (- to +).
        :param pricing_strategy: The strategy that provides the Fair Value (FV).
        :param offset: The tick offset from FV to place orders.
        :param max_signal: The signal magnitude at which we trade 100% of our available limit.
        """
        super().__init__(symbol)
        self.signal_strategy = signal_strategy
        self.pricing_strategy = pricing_strategy
        self.offset = offset
        self.max_signal = max_signal

    def act(self, state: TradingState) -> None:
        fv = self.pricing_strategy.get_price(state)
        signal = self.signal_strategy.get_signal(state)

        if fv is None or signal is None:
            return

        fv = round(fv)
        position = state.position.get(self.symbol, 0)
        
        # Calculate how much volume we WANT to trade based on signal strength.
        # We cap the multiplier at 1.0 (100% of our limit)
        strength = min(abs(signal) / self.max_signal, 1.0)
        
        # If the signal is essentially zero, don't place orders.
        if strength < 0.01:
            return

        if signal > 0:
            # Bullish signal: We want to be long. Place a buy order below FV.
            max_to_buy = self.limit - position
            to_buy = int(max_to_buy * strength)
            if to_buy > 0:
                buy_price = fv - self.offset
                self.buy(buy_price, to_buy, f"Signal Buy ({signal:.2f})")

        elif signal < 0:
            # Bearish signal: We want to be short. Place a sell order above FV.
            max_to_sell = self.limit + position
            to_sell = int(max_to_sell * strength)
            if to_sell > 0:
                sell_price = fv + self.offset
                self.sell(sell_price, to_sell, f"Signal Sell ({signal:.2f})")

    def save(self) -> JSON:
        return {
            "signal_state": self.signal_strategy.save(),
            "pricing_state": self.pricing_strategy.save()
        }

    def load(self, data: JSON) -> None:
        if isinstance(data, dict):
            if "signal_state" in data:
                self.signal_strategy.load(data["signal_state"])
            if "pricing_state" in data:
                self.pricing_strategy.load(data["pricing_state"])

