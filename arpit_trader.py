"""
Round 3 trader — HydrogelEngine + VelvetVoucherEngine.

HydrogelEngine:  Conservative EMA-based MM (source: robust_round3_bot, +42k/3d)
VelvetVoucherEngine: Integrated VE hedge + VEV strip (source: TradervR3_48, +150k/3d)
"""

import json
from typing import Dict, List

from datamodel import Order, TradingState
from strategies.arpit import (
    HYDROGEL, VELVET,
    HydrogelEngine, VelvetVoucherEngine, load_memory,
)
from strategies.logger import Logger

logger = Logger()


class Trader:
    def __init__(self) -> None:
        self.hydrogel_engine = HydrogelEngine()
        self.velvet_voucher_engine = VelvetVoucherEngine()

    def run(self, state: TradingState):
        memory = load_memory(state.traderData)
        result: Dict[str, List[Order]] = {}

        # Reset day-boundary state
        last_ts = memory.get("last_timestamp")
        if last_ts is not None and state.timestamp < last_ts:
            memory["hp_state"] = self.hydrogel_engine.default_state()
        memory["last_timestamp"] = state.timestamp

        # HP: independent engine
        if HYDROGEL in state.order_depths:
            try:
                result[HYDROGEL] = self.hydrogel_engine.run(state, memory)
            except Exception as e:
                logger.print(f"[HP ERROR] {type(e).__name__}: {e}")

        # VE + all VEV vouchers: integrated engine
        if VELVET in state.order_depths:
            try:
                ve_vev_orders = self.velvet_voucher_engine.run(state, memory)
                result.update(ve_vev_orders)
            except Exception as e:
                logger.print(f"[VEV ERROR] {type(e).__name__}: {e}")

        # Log positions and key metrics for the visualizer
        positions = state.position
        logger.print(f"ts={state.timestamp} pos={dict(positions)}")

        trader_data = json.dumps(memory, separators=(",", ":"))
        conversions = 0

        logger.flush(state, result, conversions, trader_data)

        return result, conversions, trader_data
