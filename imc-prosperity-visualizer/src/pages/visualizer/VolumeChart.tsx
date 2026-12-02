import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { getAskColor, getBidColor } from '../../utils/colors.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface VolumeChartProps {
  symbol: ProsperitySymbol;
}

export function VolumeChart({ symbol }: VolumeChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    const nextSeries: Highcharts.SeriesOptionsType[] = [
      { type: 'column', name: 'Bid 3', color: getBidColor(0.5), data: [] },
      { type: 'column', name: 'Bid 2', color: getBidColor(0.75), data: [] },
      { type: 'column', name: 'Bid 1', color: getBidColor(1.0), data: [] },
      { type: 'column', name: 'Ask 1', color: getAskColor(1.0), data: [] },
      { type: 'column', name: 'Ask 2', color: getAskColor(0.75), data: [] },
      { type: 'column', name: 'Ask 3', color: getAskColor(0.5), data: [] },
    ];

    for (const row of algorithm.activityLogs) {
      if (row.product !== symbol) {
        continue;
      }

      for (let i = 0; i < row.bidVolumes.length; i++) {
        (nextSeries[2 - i] as { data: [number, number][] }).data.push([row.timestamp, row.bidVolumes[i]]);
      }

      for (let i = 0; i < row.askVolumes.length; i++) {
        (nextSeries[i + 3] as { data: [number, number][] }).data.push([row.timestamp, row.askVolumes[i]]);
      }
    }

    return nextSeries;
  }, [algorithm, symbol]);

  return <Chart title={`${symbol} - Volume`} series={series} />;
}
