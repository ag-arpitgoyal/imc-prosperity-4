#!/usr/bin/env python3
import os
import re
import sys
import subprocess


def generate_trader(output_filename="unbundled_trader.py"):
    strategies_dir = "strategies"
    if not os.path.exists(strategies_dir):
        print(f"Error: {strategies_dir} directory not found.")
        sys.exit(1)

    imports = []

    for filename in sorted(os.listdir(strategies_dir)):
        if not filename.endswith(".py") or filename in [
            "__init__.py",
            "datamodel.py",
            "logger.py",
        ]:
            continue

        filepath = os.path.join(strategies_dir, filename)
        module_name = filename[:-3]

        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        # Find all class definitions
        classes = re.findall(
            r"^class\s+([A-Za-z0-9_]+)\b", content, re.MULTILINE
        )

        # Filter out random utility classes
        classes = [c for c in classes if c != "UnImplementedException"]

        if classes:
            class_list = ", ".join(classes)
            imports.append(
                f"from strategies.{module_name} import {class_list}"
            )

    template = f"""import json
from datamodel import Symbol, TradingState, Order
from strategies.strategy import limits, strategies, logger
{chr(10).join(imports)}

HP = "HYDROGEL_PACK"
VE = "VELVETFRUIT_EXTRACT"
VEV_40 = "VEV_4000"
VEV_45 = "VEV_4500"
VEV_50 = "VEV_5000"
VEV_51 = "VEV_5100"
VEV_52 = "VEV_5200"
VEV_53 = "VEV_5300"
VEV_54 = "VEV_5400"
VEV_55 = "VEV_5500"
VEV_60 = "VEV_6000"
VEV_65 = "VEV_6500"

class Trader:
    def __init__(self) -> None:
        # 1. Define global position limits

        limits[HP] = 200
        limits[VE] = 200

        limits[VEV_40] = 300
        limits[VEV_45] = 300
        limits[VEV_50] = 300
        limits[VEV_51] = 300
        limits[VEV_52] = 300
        limits[VEV_53] = 300
        limits[VEV_54] = 300
        limits[VEV_55] = 300
        limits[VEV_60] = 300
        limits[VEV_65] = 300


        # 2. Initialize your strategies here
        # They will automatically register themselves in the global `strategies` dict.

        self.strategies = strategies

    def run(self, state: TradingState) -> tuple[dict[Symbol, list[Order]], int, str]:
        # Load previous internal state (e.g. SMA histories) from traderData
        if state.traderData:
            try:
                saved_data = json.loads(state.traderData)
                for symbol, strat_state in saved_data.items():
                    if symbol in self.strategies:
                        self.strategies[symbol].load(strat_state)
            except Exception as e:
                logger.print(f"Error loading traderData: {{e}}")

        orders: dict[Symbol, list[Order]] = {{}}

        # Execute each initialized strategy
        for symbol, strategy in self.strategies.items():
            strat_orders = strategy.run(state)
            if strat_orders:
                orders[symbol] = strat_orders

        # Save all internal histories back to traderData
        trader_data_dict = {{}}
        for symbol, strategy in self.strategies.items():
            strat_state = strategy.save()
            if strat_state is not None:
                trader_data_dict[symbol] = strat_state

        trader_data = json.dumps(trader_data_dict)
        conversions = 0

        # Flush the logs for the visualizer
        logger.flush(state, orders, conversions, trader_data)

        return orders, conversions, trader_data
"""
    with open(output_filename, "w", encoding="utf-8") as f:
        f.write(template)

    print(
        f"✅ Successfully initialized {output_filename} with encapsulated Trader class!"
    )

    # Attempt to format
    formatters = [
        (
            [sys.executable, "-m", "ruff", "format", output_filename],
            "Ruff (module)",
        ),
        (
            [sys.executable, "-m", "black", "-q", output_filename],
            "Black (module)",
        ),
        (["ruff", "format", output_filename], "Ruff (global)"),
        (["black", "-q", output_filename], "Black (global)"),
    ]

    for cmd, name in formatters:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                print(f"✨ Formatted with {name}!")
                return
        except FileNotFoundError:
            continue


if __name__ == "__main__":
    if len(sys.argv) > 1:
        output = sys.argv[1]
    else:
        output = os.path.join("active", "unbundled_trader.py")
    generate_trader(output)
