import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface ProfitLossChartProps {
  symbols: string[];
}

export function ProfitLossChart({ symbols }: ProfitLossChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    const dataByTimestamp = new Map<number, number>();
    for (const row of algorithm.activityLogs) {
      if (!dataByTimestamp.has(row.timestamp)) {
        dataByTimestamp.set(row.timestamp, row.profitLoss);
      } else {
        dataByTimestamp.set(row.timestamp, dataByTimestamp.get(row.timestamp)! + row.profitLoss);
      }
    }

    const nextSeries: Highcharts.SeriesOptionsType[] = [
      {
        type: 'line',
        name: 'Total',
        data: [...dataByTimestamp.keys()].map(timestamp => [timestamp, dataByTimestamp.get(timestamp)]),
      },
    ];

    symbols.forEach(symbol => {
      const data: [number, number][] = [];

      for (const row of algorithm.activityLogs) {
        if (row.product === symbol) {
          data.push([row.timestamp, row.profitLoss]);
        }
      }

      nextSeries.push({
        type: 'line',
        name: symbol,
        data,
        dashStyle: 'Dash',
      });
    });

    return nextSeries;
  }, [algorithm, symbols]);

  return <Chart title="Profit / Loss" series={series} />;
}
