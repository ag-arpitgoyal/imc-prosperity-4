import { Algorithm } from '../models.ts';

function downloadCsv(filename: string, csvContent: string): void {
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function exportActivityLogsCsv(algorithm: Algorithm): void {
  const headers = [
    'day',
    'timestamp',
    'product',
    'bid_price_1',
    'bid_volume_1',
    'bid_price_2',
    'bid_volume_2',
    'bid_price_3',
    'bid_volume_3',
    'ask_price_1',
    'ask_volume_1',
    'ask_price_2',
    'ask_volume_2',
    'ask_price_3',
    'ask_volume_3',
    'mid_price',
    'profit_loss',
  ];

  const rows = algorithm.activityLogs.map(row => [
    row.day,
    row.timestamp,
    row.product,
    row.bidPrices[0] ?? '',
    row.bidVolumes[0] ?? '',
    row.bidPrices[1] ?? '',
    row.bidVolumes[1] ?? '',
    row.bidPrices[2] ?? '',
    row.bidVolumes[2] ?? '',
    row.askPrices[0] ?? '',
    row.askVolumes[0] ?? '',
    row.askPrices[1] ?? '',
    row.askVolumes[1] ?? '',
    row.askPrices[2] ?? '',
    row.askVolumes[2] ?? '',
    row.midPrice,
    row.profitLoss,
  ]);

  const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
  downloadCsv('activity_logs.csv', csv);
}

export function exportTradeHistoryCsv(algorithm: Algorithm): void {
  if (!algorithm.tradeHistory || algorithm.tradeHistory.length === 0) return;

  const headers = ['day', 'timestamp', 'symbol', 'buyer', 'seller', 'price', 'quantity', 'currency'];
  const rows = algorithm.tradeHistory.map(t => [
    t.day,
    t.timestamp,
    t.symbol,
    t.buyer,
    t.seller,
    t.price,
    t.quantity,
    t.currency,
  ]);

  const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
  downloadCsv('trade_history.csv', csv);
}

export function exportChartDataCsv(filename: string, headers: string[], rows: (string | number)[][]): void {
  const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
  downloadCsv(filename, csv);
}
