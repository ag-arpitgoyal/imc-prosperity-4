import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface TransportChartProps {
  symbol: ProsperitySymbol;
}

export function TransportChart({ symbol }: TransportChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    const transportFeesData: [number, number][] = [];
    const importTariffData: [number, number][] = [];
    const exportTariffData: [number, number][] = [];

    for (const row of algorithm.data) {
      const observation = row.state.observations.conversionObservations[symbol];
      if (observation === undefined) {
        continue;
      }

      transportFeesData.push([row.state.timestamp, observation.transportFees]);
      importTariffData.push([row.state.timestamp, observation.importTariff]);
      exportTariffData.push([row.state.timestamp, observation.exportTariff]);
    }

    return [
      { type: 'line', name: 'Transport fees', data: transportFeesData },
      { type: 'line', name: 'Import tariff', marker: { symbol: 'triangle' }, data: importTariffData },
      { type: 'line', name: 'Export tariff', marker: { symbol: 'triangle-down' }, data: exportTariffData },
    ];
  }, [algorithm, symbol]);

  return <Chart title={`${symbol} - Transport`} series={series} />;
}
