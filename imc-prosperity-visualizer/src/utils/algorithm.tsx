import { Text } from '@mantine/core';
import { ReactNode } from 'react';
import {
  ActivityLogRow,
  Algorithm,
  AlgorithmDataRow,
  AlgorithmSummary,
  BacktestMetrics,
  CompressedAlgorithmDataRow,
  CompressedListing,
  CompressedObservations,
  CompressedOrder,
  CompressedOrderDepth,
  CompressedTrade,
  CompressedTradingState,
  ConversionObservation,
  Listing,
  Observation,
  Order,
  OrderDepth,
  Product,
  ProsperitySymbol,
  Trade,
  TradeHistoryEntry,
  TradingState,
} from '../models.ts';
import { authenticatedAxios } from './axios.ts';

export class AlgorithmParseError extends Error {
  public constructor(public readonly node: ReactNode) {
    super('Failed to parse algorithm logs');
  }
}

function getColumnValues(columns: string[], indices: number[]): number[] {
  const values: number[] = [];

  for (const index of indices) {
    const value = columns[index];
    if (value !== '') {
      values.push(parseFloat(value));
    }
  }

  return values;
}

// Per-parse mutable state used to forward-fill mid prices across ticks. We
// need to carry the "last valid mid per product" as we iterate through the
// CSV rows so a bad row can inherit the previous tick's price rather than
// crashing to zero.
interface ActivityLogParseState {
  lastMidByProduct: Map<string, number>;
  forwardFilled: number;
  dropped: number;
}

function createActivityLogParseState(): ActivityLogParseState {
  return {
    lastMidByProduct: new Map(),
    forwardFilled: 0,
    dropped: 0,
  };
}

// Convert one semicolon-split activity-log row to an `ActivityLogRow`, or
// return `null` when the row has no usable market data.
//
// Why this is non-trivial: the Prosperity backtester emits empty `bid_*` /
// `ask_*` columns and writes `mid_price = 0.0` on ticks where the orderbook
// has no resting orders on either side. `Number('')` is `0` in JS, so if we
// feed those rows to a chart unchanged they plot real `y = 0` points that
// appear as vertical spikes from the surrounding price level (~10k) down to
// zero and back.
//
// Worse: on the Profit / Loss chart those bogus mids cascaded into
// fake-looking `-1M` dips on the **Total** line, because dropping the row
// (our previous fix) made the per-timestamp sum lose one product's
// contribution. Keeping the row with a forward-filled mid fixes that: the
// Total sum is complete at every timestamp, and the mid-price line has no
// dropouts.
//
// The P&L column is left as the backtester wrote it — empirically it's
// within a fraction of a unit of the neighbors at these ticks (the
// backtester computes it from its own internal book state, not from the
// `mid_price` it writes), so copying it through preserves accuracy without
// introducing staleness.
//
// The only case we still drop a row is the pathological "bad mid on a
// product's very first appearance" — there's no prior value to forward-fill
// from, so we have no choice.
function tryParseActivityLogRow(columns: string[], state: ActivityLogParseState): ActivityLogRow | null {
  if (columns.length < 17) {
    state.dropped += 1;
    return null;
  }

  const product = columns[2];
  const rawMid = Number(columns[15]);
  const midValid = columns[15] !== '' && Number.isFinite(rawMid) && rawMid > 0;

  let midPrice: number;
  if (midValid) {
    midPrice = rawMid;
    state.lastMidByProduct.set(product, rawMid);
  } else {
    const prev = state.lastMidByProduct.get(product);
    if (prev === undefined) {
      state.dropped += 1;
      return null;
    }
    midPrice = prev;
    state.forwardFilled += 1;
  }

  const rawPnl = Number(columns[16]);
  return {
    day: Number(columns[0]),
    timestamp: Number(columns[1]),
    product,
    bidPrices: getColumnValues(columns, [3, 5, 7]),
    bidVolumes: getColumnValues(columns, [4, 6, 8]),
    askPrices: getColumnValues(columns, [9, 11, 13]),
    askVolumes: getColumnValues(columns, [10, 12, 14]),
    midPrice,
    profitLoss: Number.isFinite(rawPnl) ? rawPnl : 0,
  };
}

function logParseStateSummary(label: string, state: ActivityLogParseState): void {
  if (state.forwardFilled === 0 && state.dropped === 0) {
    return;
  }
  const parts: string[] = [];
  if (state.forwardFilled > 0) {
    parts.push(`forward-filled mid on ${state.forwardFilled} empty-orderbook tick(s)`);
  }
  if (state.dropped > 0) {
    parts.push(`dropped ${state.dropped} tick(s) with no prior data`);
  }
  console.warn(`[${label}] ${parts.join('; ')}`);
}

function getActivityLogs(logLines: string[]): ActivityLogRow[] {
  const headerIndex = logLines.indexOf('Activities log:');
  if (headerIndex === -1) {
    return [];
  }

  const rows: ActivityLogRow[] = [];
  const state = createActivityLogParseState();

  for (let i = headerIndex + 2; i < logLines.length; i++) {
    const line = logLines[i];
    if (line === '') {
      break;
    }

    const row = tryParseActivityLogRow(line.split(';'), state);
    if (row !== null) {
      rows.push(row);
    }
  }

  logParseStateSummary('activity-log', state);
  return rows;
}

function decompressListings(compressed: CompressedListing[]): Record<ProsperitySymbol, Listing> {
  const listings: Record<ProsperitySymbol, Listing> = {};

  for (const [symbol, product, denomination] of compressed) {
    listings[symbol] = {
      symbol,
      product,
      denomination,
    };
  }

  return listings;
}

function decompressOrderDepths(
  compressed: Record<ProsperitySymbol, CompressedOrderDepth>,
): Record<ProsperitySymbol, OrderDepth> {
  const orderDepths: Record<ProsperitySymbol, OrderDepth> = {};

  for (const [symbol, [buyOrders, sellOrders]] of Object.entries(compressed)) {
    orderDepths[symbol] = {
      buyOrders,
      sellOrders,
    };
  }

  return orderDepths;
}

function decompressTrades(compressed: CompressedTrade[]): Record<ProsperitySymbol, Trade[]> {
  const trades: Record<ProsperitySymbol, Trade[]> = {};

  for (const [symbol, price, quantity, buyer, seller, timestamp] of compressed) {
    if (trades[symbol] === undefined) {
      trades[symbol] = [];
    }

    trades[symbol].push({
      symbol,
      price,
      quantity,
      buyer,
      seller,
      timestamp,
    });
  }

  return trades;
}

function decompressObservations(compressed: CompressedObservations): Observation {
  const conversionObservations: Record<Product, ConversionObservation> = {};

  for (const [
    product,
    [bidPrice, askPrice, transportFees, exportTariff, importTariff, sugarPrice, sunlightIndex],
  ] of Object.entries(compressed[1])) {
    conversionObservations[product] = {
      bidPrice,
      askPrice,
      transportFees,
      exportTariff,
      importTariff,
      sugarPrice,
      sunlightIndex,
    };
  }

  return {
    plainValueObservations: compressed[0],
    conversionObservations,
  };
}

function decompressState(compressed: CompressedTradingState): TradingState {
  return {
    timestamp: compressed[0],
    traderData: compressed[1],
    listings: decompressListings(compressed[2]),
    orderDepths: decompressOrderDepths(compressed[3]),
    ownTrades: decompressTrades(compressed[4]),
    marketTrades: decompressTrades(compressed[5]),
    position: compressed[6],
    observations: decompressObservations(compressed[7]),
  };
}

function decompressOrders(compressed: CompressedOrder[]): Record<ProsperitySymbol, Order[]> {
  const orders: Record<ProsperitySymbol, Order[]> = {};

  for (const [symbol, price, quantity] of compressed) {
    if (orders[symbol] === undefined) {
      orders[symbol] = [];
    }

    orders[symbol].push({
      symbol,
      price,
      quantity,
    });
  }

  return orders;
}

function decompressDataRow(compressed: CompressedAlgorithmDataRow, sandboxLogs: string): AlgorithmDataRow {
  return {
    state: decompressState(compressed[0]),
    orders: decompressOrders(compressed[1]),
    conversions: compressed[2],
    traderData: compressed[3],
    algorithmLogs: compressed[4],
    sandboxLogs,
  };
}

function getAlgorithmData(logLines: string[]): AlgorithmDataRow[] {
  const headerIndex = logLines.indexOf('Sandbox logs:');
  if (headerIndex === -1) {
    return [];
  }

  const rows: AlgorithmDataRow[] = [];
  let nextSandboxLogs = '';

  const sandboxLogPrefix = '  "sandboxLog": ';
  const lambdaLogPrefix = '  "lambdaLog": ';

  for (let i = headerIndex + 1; i < logLines.length; i++) {
    const line = logLines[i];
    if (line.endsWith(':')) {
      break;
    }

    if (line.startsWith(sandboxLogPrefix)) {
      nextSandboxLogs = JSON.parse(line.substring(sandboxLogPrefix.length, line.length - 1)).trim();

      if (nextSandboxLogs.startsWith('Conversion request')) {
        const lastRow = rows[rows.length - 1];
        lastRow.sandboxLogs += (lastRow.sandboxLogs.length > 0 ? '\n' : '') + nextSandboxLogs;

        nextSandboxLogs = '';
      }

      continue;
    }

    if (!line.startsWith(lambdaLogPrefix) || line === '  "lambdaLog": "",') {
      continue;
    }

    const start = line.indexOf('[[');
    const end = line.lastIndexOf(']') + 1;

    try {
      const compressedDataRow = JSON.parse(JSON.parse('"' + line.substring(start, end) + '"'));
      rows.push(decompressDataRow(compressedDataRow, nextSandboxLogs));
    } catch (err) {
      console.log(line);
      console.error(err);

      throw new AlgorithmParseError(
        <>
          <Text>Logs are in invalid format. Could not parse the following line:</Text>
          <Text>{line}</Text>
        </>,
      );
    }
  }

  return rows;
}

interface BacktesterLogEntry {
  day: number;
  timestamp: number;
  sandboxLog: string;
  lambdaLog: string;
}

interface BacktesterTradeEntry {
  day: number;
  timestamp: number;
  buyer: string;
  seller: string;
  symbol: string;
  currency: string;
  price: number;
  quantity: number;
}

interface BacktesterJson {
  submissionId?: string;
  activitiesLog: string;
  logs: BacktesterLogEntry[];
  tradeHistory: BacktesterTradeEntry[];
}

function parseBacktesterActivityLogs(activitiesLogStr: string): ActivityLogRow[] {
  const lines = activitiesLogStr.split('\n');
  const rows: ActivityLogRow[] = [];
  const state = createActivityLogParseState();

  for (let i = 1; i < lines.length; i++) {
    const line = lines[i];
    if (line === '') continue;

    const row = tryParseActivityLogRow(line.split(';'), state);
    if (row !== null) {
      rows.push(row);
    }
  }

  logParseStateSummary('backtester-log', state);
  return rows;
}

function parseBacktesterLambdaLogs(logs: BacktesterLogEntry[]): AlgorithmDataRow[] {
  const rows: AlgorithmDataRow[] = [];

  for (const entry of logs) {
    if (!entry.lambdaLog) continue;

    const line = entry.lambdaLog;
    const start = line.indexOf('[[');
    const end = line.lastIndexOf(']') + 1;
    if (start === -1 || end === 0) continue;

    try {
      const compressedDataRow = JSON.parse(line.substring(start, end));
      rows.push(decompressDataRow(compressedDataRow, entry.sandboxLog || ''));
    } catch {
      try {
        const compressedDataRow = JSON.parse(JSON.parse('"' + line.substring(start, end) + '"'));
        rows.push(decompressDataRow(compressedDataRow, entry.sandboxLog || ''));
      } catch {
        // skip unparseable entries
      }
    }
  }

  return rows;
}

function isBacktesterJson(text: string): boolean {
  const trimmed = text.trim();
  if (!trimmed.startsWith('{')) return false;
  try {
    const obj = JSON.parse(trimmed);
    return typeof obj === 'object' && obj !== null && 'activitiesLog' in obj && 'logs' in obj;
  } catch {
    return false;
  }
}

function parseBacktesterTradeHistory(entries: BacktesterTradeEntry[]): TradeHistoryEntry[] {
  return entries.map(e => ({
    day: e.day,
    timestamp: e.timestamp,
    buyer: e.buyer,
    seller: e.seller,
    symbol: e.symbol,
    currency: e.currency,
    price: e.price,
    quantity: e.quantity,
  }));
}

function parseLambdaLogTexts(logs: BacktesterLogEntry[]): { timestamp: number; text: string }[] {
  const result: { timestamp: number; text: string }[] = [];
  for (const entry of logs) {
    if (entry.lambdaLog && entry.lambdaLog.trim()) {
      result.push({ timestamp: entry.timestamp, text: entry.lambdaLog });
    }
  }
  return result;
}

function parseBacktesterFormat(text: string, summary?: AlgorithmSummary): Algorithm {
  const json: BacktesterJson = JSON.parse(text.trim());

  const activityLogs = parseBacktesterActivityLogs(json.activitiesLog);
  const data = parseBacktesterLambdaLogs(json.logs);
  const tradeHistory = json.tradeHistory ? parseBacktesterTradeHistory(json.tradeHistory) : [];
  const lambdaLogTexts = parseLambdaLogTexts(json.logs);

  if (activityLogs.length === 0) {
    throw new AlgorithmParseError(<Text>Backtester log has no activity data.</Text>);
  }

  return {
    summary,
    activityLogs,
    data,
    tradeHistory,
    lambdaLogTexts,
  };
}

export function parseMetricsJson(text: string): BacktestMetrics {
  const json = JSON.parse(text);
  return {
    datasetId: json.dataset_id,
    day: json.day,
    finalPnlByProduct: json.final_pnl_by_product,
    finalPnlTotal: json.final_pnl_total,
    generatedAt: json.generated_at,
    matching: {
      priceSlippageBps: json.matching.price_slippage_bps,
      queuePenetration: json.matching.queue_penetration,
      tradeMatchMode: json.matching.trade_match_mode,
    },
    ownTradeCount: json.own_trade_count,
    runId: json.run_id,
    tickCount: json.tick_count,
    traderPath: json.trader_path,
  };
}

export function mergeAlgorithms(algorithms: Algorithm[]): Algorithm {
  if (algorithms.length === 0) {
    throw new AlgorithmParseError(<Text>No algorithm data to merge.</Text>);
  }

  if (algorithms.length === 1) return algorithms[0];

  const merged: Algorithm = {
    summary: algorithms[0].summary,
    activityLogs: [],
    data: [],
    tradeHistory: [],
    lambdaLogTexts: [],
  };

  for (const algo of algorithms) {
    merged.activityLogs.push(...algo.activityLogs);
    merged.data.push(...algo.data);
    if (algo.tradeHistory) merged.tradeHistory.push(...algo.tradeHistory);
    if (algo.lambdaLogTexts) merged.lambdaLogTexts!.push(...algo.lambdaLogTexts);
  }

  merged.activityLogs.sort((a, b) => a.day - b.day || a.timestamp - b.timestamp);
  merged.data.sort((a, b) => a.state.timestamp - b.state.timestamp);

  // When merging multiple days, each day has timestamps 0..999900.
  // Offset timestamps so they're unique and sequential across days.
  const days = [...new Set(merged.activityLogs.map(r => r.day))].sort((a, b) => a - b);
  if (days.length > 1) {
    const dayOffset = new Map<number, number>();
    days.forEach((d, i) => dayOffset.set(d, i * 1_000_000));

    for (const row of merged.activityLogs) {
      row.timestamp += dayOffset.get(row.day)!;
    }
    for (const row of merged.data) {
      row.state.timestamp += dayOffset.get(
        // data rows don't have a day field; infer from the original timestamp range
        days.find(d => dayOffset.get(d)! <= row.state.timestamp) ?? days[0],
      )!;
    }
  }

  return merged;
}

export function parseAlgorithmLogs(logs: string, summary?: AlgorithmSummary): Algorithm {
  if (isBacktesterJson(logs)) {
    return parseBacktesterFormat(logs, summary);
  }

  const logLines = logs.trim().split(/\r?\n/);

  const activityLogs = getActivityLogs(logLines);
  const data = getAlgorithmData(logLines);

  if (activityLogs.length === 0 && data.length === 0) {
    throw new AlgorithmParseError(
      <Text>
        Logs are empty, either something went wrong with your submission or your backtester logs in a different format
        than Prosperity&apos;s submission environment.
      </Text>,
    );
  }

  if (activityLogs.length === 0) {
    throw new AlgorithmParseError(
      /* prettier-ignore */
      <Text>Logs are in invalid format (no activity logs found).</Text>,
    );
  }

  return {
    summary,
    activityLogs,
    data,
    tradeHistory: [],
  };
}

export async function getAlgorithmLogsUrl(algorithmId: string): Promise<string> {
  const urlResponse = await authenticatedAxios.get(
    `https://bz97lt8b1e.execute-api.eu-west-1.amazonaws.com/prod/submission/logs/${algorithmId}`,
  );

  return urlResponse.data;
}

function downloadFile(url: string): void {
  const link = document.createElement('a');
  link.href = url;
  link.download = new URL(url).pathname.split('/').pop()!;
  link.target = '_blank';
  link.rel = 'noreferrer';

  document.body.appendChild(link);
  link.click();
  link.remove();
}

export async function downloadAlgorithmLogs(algorithmId: string): Promise<void> {
  const logsUrl = await getAlgorithmLogsUrl(algorithmId);
  downloadFile(logsUrl);
}

export async function downloadAlgorithmResults(algorithmId: string): Promise<void> {
  const detailsResponse = await authenticatedAxios.get(
    `https://bz97lt8b1e.execute-api.eu-west-1.amazonaws.com/prod/results/tutorial/${algorithmId}`,
  );

  downloadFile(detailsResponse.data.algo.summary.activitiesLog);
}
