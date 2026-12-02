import { Anchor, Code, Container, Skeleton, Stack, Text } from '@mantine/core';
import { lazy, ReactNode, Suspense, useEffect, useState } from 'react';
import { HomeCard } from './HomeCard.tsx';
import { LoadComparison } from './LoadComparison.tsx';
import { LoadFromFile } from './LoadFromFile.tsx';
import { LoadFromProsperity } from './LoadFromProsperity.tsx';
import { LoadFromUrl } from './LoadFromUrl.tsx';
import { RunHistory } from './RunHistory.tsx';

const ScrollableCodeHighlight = lazy(async () => ({
  default: (await import('../../components/ScrollableCodeHighlight.tsx')).ScrollableCodeHighlight,
}));

export function HomePage({ isRouteVisible = true }: { isRouteVisible?: boolean }): ReactNode {
  const [showExampleCode, setShowExampleCode] = useState(false);
  const exampleCode = `
import json
from typing import Any

from datamodel import Listing, Observation, Order, OrderDepth, ProsperityEncoder, Symbol, Trade, TradingState


class Logger:
    def __init__(self) -> None:
        self.logs = ""
        self.max_log_length = 3750

    def print(self, *objects: Any, sep: str = " ", end: str = "\\n") -> None:
        self.logs += sep.join(map(str, objects)) + end

    def flush(self, state: TradingState, orders: dict[Symbol, list[Order]], conversions: int, trader_data: str) -> None:
        base_length = len(
            self.to_json(
                [
                    self.compress_state(state, ""),
                    self.compress_orders(orders),
                    conversions,
                    "",
                    "",
                ]
            )
        )

        # We truncate state.traderData, trader_data, and self.logs to the same max. length to fit the log limit
        max_item_length = (self.max_log_length - base_length) // 3

        print(
            self.to_json(
                [
                    self.compress_state(state, self.truncate(state.traderData, max_item_length)),
                    self.compress_orders(orders),
                    conversions,
                    self.truncate(trader_data, max_item_length),
                    self.truncate(self.logs, max_item_length),
                ]
            )
        )

        self.logs = ""

    def compress_state(self, state: TradingState, trader_data: str) -> list[Any]:
        return [
            state.timestamp,
            trader_data,
            self.compress_listings(state.listings),
            self.compress_order_depths(state.order_depths),
            self.compress_trades(state.own_trades),
            self.compress_trades(state.market_trades),
            state.position,
            self.compress_observations(state.observations),
        ]

    def compress_listings(self, listings: dict[Symbol, Listing]) -> list[list[Any]]:
        compressed = []
        for listing in listings.values():
            compressed.append([listing.symbol, listing.product, listing.denomination])

        return compressed

    def compress_order_depths(self, order_depths: dict[Symbol, OrderDepth]) -> dict[Symbol, list[Any]]:
        compressed = {}
        for symbol, order_depth in order_depths.items():
            compressed[symbol] = [order_depth.buy_orders, order_depth.sell_orders]

        return compressed

    def compress_trades(self, trades: dict[Symbol, list[Trade]]) -> list[list[Any]]:
        compressed = []
        for arr in trades.values():
            for trade in arr:
                compressed.append(
                    [
                        trade.symbol,
                        trade.price,
                        trade.quantity,
                        trade.buyer,
                        trade.seller,
                        trade.timestamp,
                    ]
                )

        return compressed

    def compress_observations(self, observations: Observation) -> list[Any]:
        conversion_observations = {}
        for product, observation in observations.conversionObservations.items():
            conversion_observations[product] = [
                observation.bidPrice,
                observation.askPrice,
                observation.transportFees,
                observation.exportTariff,
                observation.importTariff,
                observation.sugarPrice,
                observation.sunlightIndex,
            ]

        return [observations.plainValueObservations, conversion_observations]

    def compress_orders(self, orders: dict[Symbol, list[Order]]) -> list[list[Any]]:
        compressed = []
        for arr in orders.values():
            for order in arr:
                compressed.append([order.symbol, order.price, order.quantity])

        return compressed

    def to_json(self, value: Any) -> str:
        return json.dumps(value, cls=ProsperityEncoder, separators=(",", ":"))

    def truncate(self, value: str, max_length: int) -> str:
        lo, hi = 0, min(len(value), max_length)
        out = ""

        while lo <= hi:
            mid = (lo + hi) // 2

            candidate = value[:mid]
            if len(candidate) < len(value):
                candidate += "..."

            encoded_candidate = json.dumps(candidate)

            if len(encoded_candidate) <= max_length:
                out = candidate
                lo = mid + 1
            else:
                hi = mid - 1

        return out


logger = Logger()


class Trader:
    def run(self, state: TradingState) -> tuple[dict[Symbol, list[Order]], int, str]:
        result = {}
        conversions = 0
        trader_data = ""

        # TODO: Add logic

        logger.flush(state, result, conversions, trader_data)
        return result, conversions, trader_data
  `.trim();

  useEffect(() => {
    if (!isRouteVisible || showExampleCode) {
      return;
    }
    const scheduleIdle =
      window.requestIdleCallback ??
      ((callback: IdleRequestCallback): number =>
        window.setTimeout(() => callback({ didTimeout: false, timeRemaining: () => 0 } as IdleDeadline), 150));
    const cancelIdle = window.cancelIdleCallback ?? window.clearTimeout;
    const handle = scheduleIdle(() => {
      setShowExampleCode(true);
    });
    return () => {
      cancelIdle(handle);
    };
  }, [isRouteVisible, showExampleCode]);

  return (
    <Container>
      <Stack>
        <HomeCard title="Welcome!">
          {/* prettier-ignore */}
          <Text>
            IMC Prosperity Visualizer for <Anchor href="https://prosperity.imc.com/" target="_blank" rel="noreferrer">IMC Prosperity</Anchor> algorithms.
            Based on jmerle&apos;s <Anchor href="https://github.com/jmerle/imc-prosperity-3-visualizer" target="_blank" rel="noreferrer">IMC Prosperity 3 visualizer</Anchor>, extended for the Rust backtester JSON format.
            Load an algorithm below to get started.
          </Text>
        </HomeCard>

        <HomeCard title="Supported Formats">
          <Text>
            This visualizer supports two log formats:
          </Text>
          <Text>
            <strong>1. Rust Backtester JSON</strong> &mdash; The <Code>submission.log</Code> files generated by the
            Rust backtester (JSON with <Code>activitiesLog</Code>, <Code>logs</Code>, and <Code>tradeHistory</Code> fields).
            Drop multiple day files to merge them into a single view.
          </Text>
          <Text>
            <strong>2. Prosperity Server Logs</strong> &mdash; The original text format from the Prosperity submission
            servers. Requires the Logger boilerplate below and uses <Code>logger.print()</Code> instead of <Code>print()</Code>:
          </Text>
          {showExampleCode ? (
            <Suspense fallback={<Skeleton height={360} radius="md" />}>
              <ScrollableCodeHighlight code={exampleCode} language="python" />
            </Suspense>
          ) : (
            <Skeleton height={360} radius="md" />
          )}
        </HomeCard>

        <LoadFromFile />
        <LoadComparison />
        <RunHistory />
        <LoadFromProsperity />
        <LoadFromUrl isRouteVisible={isRouteVisible} />
      </Stack>
    </Container>
  );
}
