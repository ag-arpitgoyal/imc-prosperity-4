from datamodel import OrderDepth, UserId, TradingState, Order
import string

TO_CHECK = "EMERALDS"


class Trader:

    # def bid(self):
    #     return 15

    def run(self, state: TradingState):
        """Only method required. It takes all buy and sell orders for all
        symbols as an input, and outputs a list of orders to be sent."""

        # print("traderData: " + state.traderData)
        # print("Observations: " + str(state.observations))

        # Orders to be placed on exchange matching engine
        result = {}
        traderData = ""  # No state needed - we check position directly
        conversions = 0
        # if state.position[TO_CHECK] == 0:
        #     result[TO_CHECK] = [Order(TO_CHECK, 100000, 1)]
        for item, pos in state.position:
            if pos != 0:
                return result, conversions, traderData

        print(f"Type of state.listings: {type(state.listings)}")

        result[TO_CHECK] = [Order(TO_CHECK, 10000, 1)]
        print(f"Placed order for: {TO_CHECK}.")

        # for item, pos in state.listings:
        #     lower = item.lower()
        #     print(f"{item=}")
        #     if lower.startswith(TO_CHECK) and pos == 0:
        #         result[item] = [Order(item, 100000, 1)]
        #         print(f"Placed order for: {item}.")
        # for product in state.order_depths:
        #     order_depth: OrderDepth = state.order_depths[product]
        #     orders: List[Order] = []
        #     acceptable_price = 10  # Participant should calculate this value
        #     print("Acceptable price : " + str(acceptable_price))
        #     print(
        #         "Buy Order depth : "
        #         + str(len(order_depth.buy_orders))
        #         + ", Sell order depth : "
        #         + str(len(order_depth.sell_orders))
        #     )
        #
        #     if len(order_depth.sell_orders) != 0:
        #         best_ask, best_ask_amount = list(
        #             order_depth.sell_orders.items()
        #         )[0]
        #         if int(best_ask) < acceptable_price:
        #             print("BUY", str(-best_ask_amount) + "x", best_ask)
        #             orders.append(Order(product, best_ask, -best_ask_amount))
        #
        #     if len(order_depth.buy_orders) != 0:
        #         best_bid, best_bid_amount = list(
        #             order_depth.buy_orders.items()
        #         )[0]
        #         if int(best_bid) > acceptable_price:
        #             print("SELL", str(best_bid_amount) + "x", best_bid)
        #             orders.append(Order(product, best_bid, -best_bid_amount))
        #
        #     result[product] = orders
        #
        return result, conversions, traderData
