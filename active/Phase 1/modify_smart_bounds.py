with open("strategies/smart_bounds.py", "r") as f:
    lines = f.readlines()

new_lines = []
for line in lines:
    if "obi_strong_threshold: float = 0.5," in line:
        new_lines.append(line)
        new_lines.append("        pennying: bool = True,\n")
        new_lines.append("        passive_order_cap: int | None = None,\n")
    elif "self.obi_strong_threshold = float(obi_strong_threshold)" in line:
        new_lines.append(line)
        new_lines.append("        self.pennying = pennying\n")
        new_lines.append("        self.passive_order_cap = passive_order_cap\n")
    elif "target_bid = best_bid + 1" in line:
        new_lines.append(line.replace("best_bid + 1", "best_bid + 1 if self.pennying else best_bid"))
    elif "target_ask = best_ask - 1" in line:
        new_lines.append(line.replace("best_ask - 1", "best_ask - 1 if self.pennying else best_ask"))
    elif "self.buy(price, narrow_buy_capacity, \"Smart Q Narrow Buy\")" in line:
        new_lines.append(line.replace("narrow_buy_capacity", "min(narrow_buy_capacity, self.passive_order_cap) if self.passive_order_cap else narrow_buy_capacity"))
    elif "self.buy(price, to_buy, \"Smart Q Wide Buy\")" in line:
        new_lines.append(line.replace("to_buy", "min(to_buy, self.passive_order_cap) if self.passive_order_cap else to_buy"))
    elif "self.sell(price, narrow_sell_capacity, \"Smart Q Narrow Sell\")" in line:
        new_lines.append(line.replace("narrow_sell_capacity", "min(narrow_sell_capacity, self.passive_order_cap) if self.passive_order_cap else narrow_sell_capacity"))
    elif "self.sell(price, to_sell, \"Smart Q Wide Sell\")" in line:
        new_lines.append(line.replace("to_sell", "min(to_sell, self.passive_order_cap) if self.passive_order_cap else to_sell"))
    else:
        new_lines.append(line)

with open("strategies/smart_bounds.py", "w") as f:
    f.writelines(new_lines)
