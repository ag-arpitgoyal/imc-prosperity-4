import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { Chart } from './Chart.tsx';
import {
  useVisualizerWorkspaceAlgorithm,
  useVisualizerWorkspaceComparisonRuns,
} from './VisualizerWorkspaceContext.tsx';

const COLORS = ['#3498db', '#e74c3c', '#2ecc71', '#f39c12', '#9b59b6', '#1abc9c', '#e67e22', '#34495e'];

export function ComparisonChart(): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();
  const comparisonRuns = useVisualizerWorkspaceComparisonRuns();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    const allRuns = [{ name: 'Current', algorithm }, ...comparisonRuns];
    return allRuns.map((run, idx) => {
      const dataByTimestamp = new Map<number, number>();
      for (const row of run.algorithm.activityLogs) {
        dataByTimestamp.set(row.timestamp, (dataByTimestamp.get(row.timestamp) ?? 0) + row.profitLoss);
      }

      return {
        type: 'line',
        name: run.name,
        data: [...dataByTimestamp.entries()].map(([ts, pnl]) => [ts, pnl]),
        color: COLORS[idx % COLORS.length],
        lineWidth: idx === 0 ? 2 : 1,
        dashStyle: idx === 0 ? 'Solid' : 'Dash',
      };
    });
  }, [algorithm, comparisonRuns]);

  return <Chart title="PnL Comparison (Multi-Run)" series={series} />;
}
