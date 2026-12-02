import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface OrderBookDepthChartProps {
  symbol: ProsperitySymbol;
}

export function OrderBookDepthChart({ symbol }: OrderBookDepthChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    // Aggregate volume at each price level across all timestamps to build a "volume profile"
    const bidProfile = new Map<number, number>();
    const askProfile = new Map<number, number>();

    for (const row of algorithm.activityLogs) {
      if (row.product !== symbol) continue;

      for (let i = 0; i < row.bidPrices.length; i++) {
        const price = row.bidPrices[i];
        const vol = row.bidVolumes[i] ?? 0;
        bidProfile.set(price, (bidProfile.get(price) ?? 0) + vol);
      }

      for (let i = 0; i < row.askPrices.length; i++) {
        const price = row.askPrices[i];
        const vol = row.askVolumes[i] ?? 0;
        askProfile.set(price, (askProfile.get(price) ?? 0) + vol);
      }
    }

    const bidData = [...bidProfile.entries()].sort((a, b) => a[0] - b[0]).map(([p, v]) => [p, v]);
    const askData = [...askProfile.entries()].sort((a, b) => a[0] - b[0]).map(([p, v]) => [p, v]);

    return [
      {
        type: 'column',
        name: 'Bid Volume',
        data: bidData,
        color: 'rgba(39, 174, 96, 0.6)',
        pointPadding: 0,
        groupPadding: 0,
      },
      {
        type: 'column',
        name: 'Ask Volume',
        data: askData,
        color: 'rgba(192, 57, 43, 0.6)',
        pointPadding: 0,
        groupPadding: 0,
      },
    ];
  }, [algorithm, symbol]);

  const chartOptions: Highcharts.Options = {
    xAxis: {
      type: 'linear',
      title: { text: 'Price' },
      crosshair: { width: 1 },
      labels: {
        rotation: -45,
      },
    },
    plotOptions: {
      series: {
        dataGrouping: { enabled: false },
      },
    },
  };

  return <Chart title={`${symbol} - Volume Profile`} series={series} options={chartOptions} />;
}
