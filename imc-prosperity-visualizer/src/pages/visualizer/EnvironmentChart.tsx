import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface EnvironmentChartProps {
  symbol: ProsperitySymbol;
}

export function EnvironmentChart({ symbol }: EnvironmentChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const { options, series } = useMemo(() => {
    const sugarPriceData: [number, number][] = [];
    const sunlightIndexData: [number, number][] = [];

    for (const row of algorithm.data) {
      const observation = row.state.observations.conversionObservations[symbol];
      if (observation === undefined) {
        continue;
      }

      sugarPriceData.push([row.state.timestamp, observation.sugarPrice]);
      sunlightIndexData.push([row.state.timestamp, observation.sunlightIndex]);
    }

    return {
      options: {
        yAxis: [{}, { opposite: true }],
      } satisfies Highcharts.Options,
      series: [
        { type: 'line', name: 'Sugar Price', marker: { symbol: 'square' }, yAxis: 0, data: sugarPriceData },
        { type: 'line', name: 'Sunlight Index', marker: { symbol: 'circle' }, yAxis: 1, data: sunlightIndexData },
      ] satisfies Highcharts.SeriesOptionsType[],
    };
  }, [algorithm, symbol]);

  return <Chart title={`${symbol} - Environment`} options={options} series={series} />;
}
