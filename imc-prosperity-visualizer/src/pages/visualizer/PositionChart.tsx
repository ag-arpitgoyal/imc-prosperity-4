import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { Algorithm, ProsperitySymbol } from '../../models.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

function getLimit(algorithm: Algorithm, symbol: ProsperitySymbol): number {
  const knownLimits: Record<string, number> = {
    RAINFOREST_RESIN: 50,
    KELP: 50,
    SQUID_INK: 50,
    CROISSANTS: 250,
    JAMS: 350,
    DJEMBES: 60,
    PICNIC_BASKET1: 60,
    PICNIC_BASKET2: 100,
    VOLCANIC_ROCK: 400,
    VOLCANIC_ROCK_VOUCHER_9500: 200,
    VOLCANIC_ROCK_VOUCHER_9750: 200,
    VOLCANIC_ROCK_VOUCHER_10000: 200,
    VOLCANIC_ROCK_VOUCHER_10250: 200,
    VOLCANIC_ROCK_VOUCHER_10500: 200,
    MAGNIFICENT_MACARONS: 75,
    ASH_COATED_OSMIUM: 80,
    INTARIAN_PEPPER_ROOT: 80,
  };

  if (knownLimits[symbol] !== undefined) {
    return knownLimits[symbol];
  }

  const positions = algorithm.data.map(row => row.state.position[symbol] || 0);
  const minPosition = Math.min(...positions);
  const maxPosition = Math.max(...positions);

  return Math.max(Math.abs(minPosition), maxPosition);
}

export interface PositionChartProps {
  symbols: string[];
}

export function PositionChart({ symbols }: PositionChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const limits = useMemo(() => {
    const nextLimits: Record<string, number> = {};
    for (const symbol of symbols) {
      nextLimits[symbol] = getLimit(algorithm, symbol);
    }
    return nextLimits;
  }, [algorithm, symbols]);

  const { options, series } = useMemo(() => {
    const posData: Record<string, [number, number][]> = {};
    const exposureData: Record<string, [number, number][]> = {};
    for (const symbol of symbols) {
      posData[symbol] = [];
      exposureData[symbol] = [];
    }

    const midPrices: Record<string, Map<number, number>> = {};
    for (const symbol of symbols) {
      midPrices[symbol] = new Map();
    }
    for (const row of algorithm.activityLogs) {
      if (midPrices[row.product]) {
        midPrices[row.product].set(row.timestamp, row.midPrice);
      }
    }

    for (const row of algorithm.data) {
      for (const symbol of symbols) {
        const position = row.state.position[symbol] || 0;
        posData[symbol].push([row.state.timestamp, (position / limits[symbol]) * 100]);
        const mid = midPrices[symbol]?.get(row.state.timestamp) ?? 0;
        exposureData[symbol].push([row.state.timestamp, position * mid]);
      }
    }

    const nextSeries: Highcharts.SeriesOptionsType[] = symbols.map((symbol, i) => ({
      type: 'line',
      name: symbol,
      data: posData[symbol],
      yAxis: 0,
      colorIndex: (i + 1) % 10,
    }));

    symbols.forEach((symbol, i) => {
      nextSeries.push({
        type: 'line',
        name: `${symbol} Exposure`,
        data: exposureData[symbol],
        yAxis: 1,
        colorIndex: (i + 1) % 10,
        dashStyle: 'Dot',
        lineWidth: 1,
        visible: false,
      });
    });

    return {
      series: nextSeries,
      options: {
        yAxis: [
          {
            title: { text: 'Position (% of limit)' },
            opposite: false,
            min: -100,
            max: 100,
          },
          {
            title: { text: 'Cash Exposure' },
            opposite: true,
          },
        ],
      } satisfies Highcharts.Options,
    };
  }, [algorithm, limits, symbols]);

  return <Chart title="Positions (% of limit) + Exposure" series={series} options={options} />;
}
