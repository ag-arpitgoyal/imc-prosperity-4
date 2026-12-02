import Highcharts from 'highcharts';
import { ReactNode, useMemo } from 'react';
import { ProsperitySymbol } from '../../models.ts';
import { getAskColor, getBidColor } from '../../utils/colors.ts';
import { Chart } from './Chart.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export interface ProductPriceChartProps {
  symbol: ProsperitySymbol;
}

export function ProductPriceChart({ symbol }: ProductPriceChartProps): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const series = useMemo((): Highcharts.SeriesOptionsType[] => {
    const nextSeries: Highcharts.SeriesOptionsType[] = [
      { type: 'line', name: 'Bid 3', color: getBidColor(0.5), marker: { symbol: 'square' }, data: [] },
      { type: 'line', name: 'Bid 2', color: getBidColor(0.75), marker: { symbol: 'circle' }, data: [] },
      { type: 'line', name: 'Bid 1', color: getBidColor(1.0), marker: { symbol: 'triangle' }, data: [] },
      { type: 'line', name: 'Mid price', color: 'gray', dashStyle: 'Dash', marker: { symbol: 'diamond' }, data: [] },
      { type: 'line', name: 'Ask 1', color: getAskColor(1.0), marker: { symbol: 'triangle-down' }, data: [] },
      { type: 'line', name: 'Ask 2', color: getAskColor(0.75), marker: { symbol: 'circle' }, data: [] },
      { type: 'line', name: 'Ask 3', color: getAskColor(0.5), marker: { symbol: 'square' }, data: [] },
    ];

    for (const row of algorithm.activityLogs) {
      if (row.product !== symbol) {
        continue;
      }

      for (let i = 0; i < row.bidPrices.length; i++) {
        (nextSeries[2 - i] as { data: [number, number][] }).data.push([row.timestamp, row.bidPrices[i]]);
      }

      (nextSeries[3] as { data: [number, number][] }).data.push([row.timestamp, row.midPrice]);

      for (let i = 0; i < row.askPrices.length; i++) {
        (nextSeries[i + 4] as { data: [number, number][] }).data.push([row.timestamp, row.askPrices[i]]);
      }
    }

    if (algorithm.tradeHistory && algorithm.tradeHistory.length > 0) {
      const buyFills: [number, number][] = [];
      const sellFills: [number, number][] = [];

      for (const trade of algorithm.tradeHistory) {
        if (trade.symbol !== symbol) continue;
        if (trade.buyer === 'SUBMISSION') {
          buyFills.push([trade.timestamp, trade.price]);
        } else if (trade.seller === 'SUBMISSION') {
          sellFills.push([trade.timestamp, trade.price]);
        }
      }

      if (buyFills.length > 0) {
        nextSeries.push({
          type: 'scatter',
          name: 'Buy Fill',
          data: buyFills,
          color: '#27ae60',
          marker: { symbol: 'triangle', radius: 6, lineWidth: 1, lineColor: '#1e8449' },
          tooltip: { pointFormat: '<b>BUY</b> @ {point.y}<br/>' },
        });
      }

      if (sellFills.length > 0) {
        nextSeries.push({
          type: 'scatter',
          name: 'Sell Fill',
          data: sellFills,
          color: '#c0392b',
          marker: { symbol: 'triangle-down', radius: 6, lineWidth: 1, lineColor: '#922b21' },
          tooltip: { pointFormat: '<b>SELL</b> @ {point.y}<br/>' },
        });
      }
    }

    return nextSeries;
  }, [algorithm, symbol]);

  return <Chart title={`${symbol} - Price`} series={series} />;
}
