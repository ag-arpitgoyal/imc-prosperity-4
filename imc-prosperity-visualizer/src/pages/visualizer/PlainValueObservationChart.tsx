import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface PlainValueObservationChartProps {
  symbol: ProsperitySymbol;
}

export function PlainValueObservationChart({ symbol }: PlainValueObservationChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const { options, series } = useMemo(() => {
    const values: [number, number][] = [];

    for (const row of algorithm.data) {
      const observation = row.state.observations.plainValueObservations[symbol];
      if (observation === undefined) {
        continue;
      }

      values.push([row.state.timestamp, observation]);
    }

    return {
      options: {
        yAxis: {
          allowDecimals: true,
        },
      } satisfies Highcharts.Options,
      series: [{ type: 'line', name: 'Value', data: values }] satisfies Highcharts.SeriesOptionsType[],
    };
  }, [algorithm, symbol]);

  return <Chart title={`${symbol} - Plain value observation`} options={options} series={series} />;
}
