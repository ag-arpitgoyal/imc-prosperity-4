import math
from datamodel import TradingState
from strategies.strategy import Strategy, JSON
from strategies.market_making import PricingStrategy

class InstitutionalMomentumStrategy(Strategy):
    """
    A strategy that analyzes `market_trades` to detect "Whale" or Institutional activity.
    It looks for massive market-taking orders (trades executed by others) that sweep the book.
    
    If it detects massive buyer-initiated volume (trades happening at or above the ask),
    it assumes an institutional buyer is accumulating and buys aggressively.
    If it detects massive seller-initiated volume (trades happening at or below the bid),
    it assumes institutional dumping and sells aggressively.
    """

    def __init__(
        self,
        symbol: str,
        pricing_strategy: PricingStrategy | None = None,
        whale_threshold: int = 15,
        follow_offset: float = 2.0,
    ):
        """
        :param symbol: The asset symbol.
        :param pricing_strategy: Optional. Used to determine the mid/fair value to classify trades.
        :param whale_threshold: The minimum volume of market trades in a single tick to trigger the signal.
        :param follow_offset: How aggressively to price our follow-up orders (e.g., best_ask + offset).
        """
        super().__init__(symbol)
        self.pricing_strategy = pricing_strategy
        self.whale_threshold = whale_threshold
        self.follow_offset = follow_offset

    def act(self, state: TradingState) -> None:
        market_trades = state.market_trades.get(self.symbol, [])
        if not market_trades:
            return

        order_depth = state.order_depths.get(self.symbol)
        if not order_depth:
            return

        best_bid = max(order_depth.buy_orders.keys()) if order_depth.buy_orders else None
        best_ask = min(order_depth.sell_orders.keys()) if order_depth.sell_orders else None
        
        if best_bid is None or best_ask is None:
            return

        # Determine reference price to classify trades as buyer-initiated or seller-initiated
        mid_price = (best_bid + best_ask) / 2.0
        if self.pricing_strategy:
            fv = self.pricing_strategy.get_price(state)
            if fv is not None:
                mid_price = fv

        buyer_initiated_vol = 0
        seller_initiated_vol = 0

        for trade in market_trades:
            # If the trade happened at or above the mid_price, a buyer crossed the spread
            if trade.price >= mid_price:
                buyer_initiated_vol += trade.quantity
            # If the trade happened below the mid_price, a seller crossed the spread
            else:
                seller_initiated_vol += trade.quantity

        position = state.position.get(self.symbol, 0)
        to_buy = self.limit - position
        to_sell = self.limit + position

        # 1. Whale Buyer Detected!
        if buyer_initiated_vol >= self.whale_threshold and buyer_initiated_vol > seller_initiated_vol:
            if to_buy > 0:
                # We want to ride the whale's momentum upwards.
                # Sweep the asks aggressively
                target_buy_price = math.floor(mid_price + self.follow_offset)
                for ask_price, ask_vol in sorted(order_depth.sell_orders.items()):
                    if ask_price <= target_buy_price and to_buy > 0:
                        qty = min(to_buy, -ask_vol)
                        if qty > 0:
                            self.buy(ask_price, qty, f"whale_buy_follow_(vol={buyer_initiated_vol})")
                            to_buy -= qty

                # Post passive bids aggressively to catch any remaining momentum
                if to_buy > 0:
                    post_price = min(math.floor(mid_price), best_bid + 1)
                    if best_ask is not None:
                        post_price = min(post_price, best_ask - 1)
                    self.buy(post_price, to_buy, f"whale_buy_passive_at_{post_price}")

        # 2. Whale Seller Detected!
        elif seller_initiated_vol >= self.whale_threshold and seller_initiated_vol > buyer_initiated_vol:
            if to_sell > 0:
                # We want to ride the whale's momentum downwards.
                # Sweep the bids aggressively
                target_sell_price = math.ceil(mid_price - self.follow_offset)
                for bid_price, bid_vol in sorted(order_depth.buy_orders.items(), reverse=True):
                    if bid_price >= target_sell_price and to_sell > 0:
                        qty = min(to_sell, bid_vol)
                        if qty > 0:
                            self.sell(bid_price, qty, f"whale_sell_follow_(vol={seller_initiated_vol})")
                            to_sell -= qty

                # Post passive asks aggressively
                if to_sell > 0:
                    post_price = max(math.ceil(mid_price), best_ask - 1)
                    if best_bid is not None:
                        post_price = max(post_price, best_bid + 1)
                    self.sell(post_price, to_sell, f"whale_sell_passive_at_{post_price}")

    def to_call_next(self) -> bool:
        # If we followed a whale, DO NOT fall back to normal market making.
        # We don't want to accidentally market make against a massive structural trend!
        return len(self.orders) == 0

    def save(self) -> JSON:
        if self.pricing_strategy:
            return self.pricing_strategy.save()
        return None

    def load(self, data: JSON) -> None:
        if self.pricing_strategy and data is not None:
            self.pricing_strategy.load(data)
