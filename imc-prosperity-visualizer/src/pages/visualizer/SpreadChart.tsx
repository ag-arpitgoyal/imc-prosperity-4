import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface SpreadChartProps {
  symbol: ProsperitySymbol;
}

export function SpreadChart({ symbol }: SpreadChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    const spreadData: [number, number][] = [];
    let spreadSum = 0;
    let count = 0;

    for (const row of algorithm.activityLogs) {
      if (row.product !== symbol) continue;
      if (row.askPrices.length > 0 && row.bidPrices.length > 0) {
        const spread = row.askPrices[0] - row.bidPrices[0];
        spreadData.push([row.timestamp, spread]);
        spreadSum += spread;
        count++;
      }
    }

    const avgSpread = count > 0 ? spreadSum / count : 0;

    return [
      {
        type: 'line',
        name: 'Spread (Ask1 - Bid1)',
        data: spreadData,
        color: '#3498db',
        lineWidth: 1,
      },
      {
        type: 'line',
        name: `Avg (${avgSpread.toFixed(2)})`,
        data: spreadData.length > 0 ? [[spreadData[0][0], avgSpread], [spreadData[spreadData.length - 1][0], avgSpread]] : [],
        color: '#e67e22',
        dashStyle: 'Dash',
        lineWidth: 2,
        enableMouseTracking: false,
      },
    ];
  }, [algorithm, symbol]);

  return <Chart title={`${symbol} - Spread`} series={series} min={0} />;
}
