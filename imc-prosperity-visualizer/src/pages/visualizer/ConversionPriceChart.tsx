import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { getAskColor, getBidColor } from '../../utils/colors.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface ConversionPriceChartProps {
  symbol: ProsperitySymbol;
}

export function ConversionPriceChart({ symbol }: ConversionPriceChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const { options, series } = useMemo(() => {
    const bidPriceData: [number, number][] = [];
    const askPriceData: [number, number][] = [];

    for (const row of algorithm.data) {
      const observation = row.state.observations.conversionObservations[symbol];
      if (observation === undefined) {
        continue;
      }

      bidPriceData.push([row.state.timestamp, observation.bidPrice]);
      askPriceData.push([row.state.timestamp, observation.askPrice]);
    }

    return {
      options: {
        yAxis: {
          opposite: true,
          allowDecimals: true,
        },
      } satisfies Highcharts.Options,
      series: [
        { type: 'line', name: 'Bid', color: getBidColor(1.0), marker: { symbol: 'triangle' }, data: bidPriceData },
        { type: 'line', name: 'Ask', color: getAskColor(1.0), marker: { symbol: 'triangle-down' }, data: askPriceData },
      ] satisfies Highcharts.SeriesOptionsType[],
    };
  }, [algorithm, symbol]);

  return <Chart title={`${symbol} - Conversion price`} options={options} series={series} />;
}
