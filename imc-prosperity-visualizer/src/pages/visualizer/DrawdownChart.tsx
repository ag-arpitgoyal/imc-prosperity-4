import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface DrawdownChartProps {
  symbols: string[];
}

export function DrawdownChart({ symbols }: DrawdownChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    const totalByTimestamp = new Map<number, number>();
    for (const row of algorithm.activityLogs) {
      totalByTimestamp.set(row.timestamp, (totalByTimestamp.get(row.timestamp) ?? 0) + row.profitLoss);
    }

    const timestamps = [...totalByTimestamp.keys()];
    const totalPnl = timestamps.map(ts => totalByTimestamp.get(ts)!);

    let peak = -Infinity;
    const drawdownData: [number, number][] = [];
    for (let i = 0; i < timestamps.length; i++) {
      peak = Math.max(peak, totalPnl[i]);
      drawdownData.push([timestamps[i], totalPnl[i] - peak]);
    }

    const nextSeries: Highcharts.SeriesOptionsType[] = [
      {
        type: 'area',
        name: 'Total Drawdown',
        data: drawdownData,
        color: 'rgba(192, 57, 43, 0.8)',
        fillColor: 'rgba(192, 57, 43, 0.2)',
        lineWidth: 2,
      },
    ];

    symbols.forEach(symbol => {
      const symbolData: [number, number][] = [];
      let symbolPeak = -Infinity;

      for (const row of algorithm.activityLogs) {
        if (row.product !== symbol) continue;
        symbolPeak = Math.max(symbolPeak, row.profitLoss);
        symbolData.push([row.timestamp, row.profitLoss - symbolPeak]);
      }

      nextSeries.push({
        type: 'line',
        name: symbol,
        data: symbolData,
        dashStyle: 'Dash',
        lineWidth: 1,
      });
    });

    return nextSeries;
  }, [algorithm, symbols]);

  return <Chart title="Drawdown (from peak)" series={series} max={0} />;
}
