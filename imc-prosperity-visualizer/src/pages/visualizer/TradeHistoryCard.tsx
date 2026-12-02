import { ActionIcon, Badge, Group, NumberInput, Select, Table, Text, Tooltip } from '@mantine/core';
import { IconLink, IconLinkOff, IconRefresh } from '@tabler/icons-react';
import { ReactNode, useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { formatNumber } from '../../utils/format.ts';
import { VisualizerCard } from './VisualizerCard.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';
import { TimestampZoomStrip } from './zoom-link/TimestampZoomStrip.tsx';
import { useZoomLink } from './zoom-link/ZoomLinkContext.tsx';
import {
  clampZoomWindow,
  timestampsToZoomWindow,
  zoomWindowToIntegerTimestamps,
} from './zoom-link/zoomRange.ts';

export function TradeHistoryCard(): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();
  const trades = algorithm.tradeHistory ?? [];
  const zoomLink = useZoomLink();
  const panelZoomId = useId();

  const domain = useMemo(() => {
    if (trades.length === 0) {
      return { xMin: 0, xMax: 1 };
    }
    let xMin = Infinity;
    let xMax = -Infinity;
    for (const t of trades) {
      xMin = Math.min(xMin, t.timestamp);
      xMax = Math.max(xMax, t.timestamp);
    }
    if (xMin === xMax) {
      xMax = xMin + 1;
    }
    return { xMin, xMax };
  }, [trades]);

  const symbols = useMemo(() => [...new Set(trades.map(t => t.symbol))].sort(), [trades]);
  const [filterSymbol, setFilterSymbol] = useState<string | null>(null);
  const [tsFrom, setTsFrom] = useState<number | string>(0);
  const [tsTo, setTsTo] = useState<number | string>(50000);
  const [syncLinked, setSyncLinked] = useState(false);
  const tsAnchorRef = useRef({ from: 0, to: 0 });

  useEffect(() => {
    setTsFrom(domain.xMin);
    setTsTo(domain.xMax);
  }, [domain.xMin, domain.xMax]);

  const tsFromNum = typeof tsFrom === 'number' ? tsFrom : 0;
  const tsToNum = typeof tsTo === 'number' ? tsTo : Infinity;
  tsAnchorRef.current = { from: tsFromNum, to: tsToNum };

  useEffect(() => {
    if (!syncLinked || !zoomLink) {
      return undefined;
    }
    const w = timestampsToZoomWindow(tsAnchorRef.current.from, tsAnchorRef.current.to, domain.xMin, domain.xMax);
    const timeline = clampZoomWindow(w.start, w.end);
    zoomLink.joinPool(
      panelZoomId,
      { timeline, plots: {} },
      {
        onTimeline: z => {
          const t = zoomWindowToIntegerTimestamps(z, domain.xMin, domain.xMax);
          setTsFrom(t.from);
          setTsTo(t.to);
        },
        onPlots: () => {},
      },
    );
    const unsub = zoomLink.subscribe(s => {
      if (s.timeline !== null) {
        const t = zoomWindowToIntegerTimestamps(s.timeline, domain.xMin, domain.xMax);
        setTsFrom(t.from);
        setTsTo(t.to);
      }
    });
    return () => {
      unsub();
      zoomLink.leavePool(panelZoomId);
    };
  }, [syncLinked, zoomLink, domain.xMin, domain.xMax, panelZoomId]);

  const filtered = useMemo(() => {
    return trades.filter(t => {
      if (filterSymbol && t.symbol !== filterSymbol) {
        return false;
      }
      if (t.timestamp < tsFromNum) {
        return false;
      }
      if (t.timestamp > tsToNum) {
        return false;
      }
      return true;
    });
  }, [trades, filterSymbol, tsFromNum, tsToNum]);

  const buyTrades = useMemo(() => filtered.filter(t => t.buyer === 'SUBMISSION'), [filtered]);
  const sellTrades = useMemo(() => filtered.filter(t => t.seller === 'SUBMISSION'), [filtered]);

  const buyCount = buyTrades.length;
  const sellCount = sellTrades.length;
  const totalBuyQty = buyTrades.reduce((s, t) => s + t.quantity, 0);
  const totalSellQty = sellTrades.reduce((s, t) => s + t.quantity, 0);
  const avgBuyPrice =
    buyCount > 0 ? buyTrades.reduce((s, t) => s + t.price * t.quantity, 0) / totalBuyQty : 0;
  const avgSellPrice =
    sellCount > 0 ? sellTrades.reduce((s, t) => s + t.price * t.quantity, 0) / totalSellQty : 0;

  const displayTrades = filtered.slice(0, 200);

  const pushZoomFromTimestamps = useCallback(
    (from: number, to: number): void => {
      setTsFrom(from);
      setTsTo(to);
      if (zoomLink && syncLinked) {
        const w = timestampsToZoomWindow(from, to, domain.xMin, domain.xMax);
        zoomLink.publishTimeline(panelZoomId, w);
      }
    },
    [zoomLink, syncLinked, domain.xMin, domain.xMax, panelZoomId],
  );

  const handleStripZoom = useCallback(
    (start: number, end: number): void => {
      const t = zoomWindowToIntegerTimestamps({ start, end }, domain.xMin, domain.xMax);
      setTsFrom(t.from);
      setTsTo(t.to);
      if (zoomLink && syncLinked) {
        zoomLink.publishTimeline(panelZoomId, { start, end });
      }
    },
    [zoomLink, syncLinked, domain.xMin, domain.xMax, panelZoomId],
  );

  const handleResetZoom = useCallback((): void => {
    setTsFrom(domain.xMin);
    setTsTo(domain.xMax);
    if (zoomLink && syncLinked) {
      zoomLink.publishTimeline(panelZoomId, { start: 0, end: 100 });
    }
  }, [zoomLink, syncLinked, domain.xMin, domain.xMax, panelZoomId]);

  const zoomPct = useMemo(
    () => timestampsToZoomWindow(tsFromNum, tsToNum, domain.xMin, domain.xMax),
    [tsFromNum, tsToNum, domain.xMin, domain.xMax],
  );

  return (
    <VisualizerCard title="Trade History">
      <Group mb="xs" gap="sm" wrap="wrap" align="flex-end">
        <Select
          size="xs"
          placeholder="All symbols"
          data={symbols}
          value={filterSymbol}
          onChange={setFilterSymbol}
          clearable
          style={{ width: 200 }}
        />
        <NumberInput
          size="xs"
          label="From"
          value={tsFrom}
          onChange={v => {
            const n = typeof v === 'number' ? v : tsFromNum;
            pushZoomFromTimestamps(n, tsToNum);
          }}
          min={0}
          step={1000}
          style={{ width: 130 }}
        />
        <NumberInput
          size="xs"
          label="To"
          value={tsTo}
          onChange={v => {
            const n = typeof v === 'number' ? v : tsToNum;
            pushZoomFromTimestamps(tsFromNum, n);
          }}
          min={0}
          step={1000}
          style={{ width: 130 }}
        />
        {zoomLink && (
          <>
            <Tooltip label={syncLinked ? 'Unlink zoom from other panels' : 'Link zoom with other linked panels'} withArrow>
              <ActionIcon
                variant={syncLinked ? 'filled' : 'subtle'}
                color={syncLinked ? 'blue' : 'gray'}
                onClick={() => setSyncLinked(v => !v)}
                aria-label="Toggle zoom sync"
              >
                {syncLinked ? <IconLink size={16} /> : <IconLinkOff size={16} />}
              </ActionIcon>
            </Tooltip>
            <Tooltip label="Reset time range" withArrow>
              <ActionIcon variant="subtle" color="gray" onClick={handleResetZoom} aria-label="Reset zoom">
                <IconRefresh size={16} />
              </ActionIcon>
            </Tooltip>
          </>
        )}
        <Badge color="green" variant="light">
          Buys: {buyCount} ({formatNumber(totalBuyQty)} qty, avg {formatNumber(avgBuyPrice, 2)})
        </Badge>
        <Badge color="red" variant="light">
          Sells: {sellCount} ({formatNumber(totalSellQty)} qty, avg {formatNumber(avgSellPrice, 2)})
        </Badge>
      </Group>

      <TimestampZoomStrip
        xMin={domain.xMin}
        xMax={domain.xMax}
        start={zoomPct.start}
        end={zoomPct.end}
        onDataZoom={handleStripZoom}
      />

      {filtered.length === 0 ? (
        <Text mt="sm">No trades in this window</Text>
      ) : (
        <Table.ScrollContainer minWidth={600} mt="sm">
          <Table withColumnBorders horizontalSpacing={8} verticalSpacing={4} striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Timestamp</Table.Th>
                <Table.Th>Symbol</Table.Th>
                <Table.Th>Side</Table.Th>
                <Table.Th>Price</Table.Th>
                <Table.Th>Qty</Table.Th>
                <Table.Th>Buyer</Table.Th>
                <Table.Th>Seller</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {displayTrades.map((trade, i) => {
                const isBuy = trade.buyer === 'SUBMISSION';
                const isSell = trade.seller === 'SUBMISSION';
                return (
                  <Table.Tr
                    key={i}
                    style={{
                      backgroundColor: isBuy
                        ? 'rgba(39, 174, 96, 0.08)'
                        : isSell
                          ? 'rgba(192, 57, 43, 0.08)'
                          : undefined,
                    }}
                  >
                    <Table.Td>{formatNumber(trade.timestamp)}</Table.Td>
                    <Table.Td>{trade.symbol}</Table.Td>
                    <Table.Td>
                      <Badge size="sm" color={isBuy ? 'green' : isSell ? 'red' : 'gray'}>
                        {isBuy ? 'BUY' : isSell ? 'SELL' : 'MARKET'}
                      </Badge>
                    </Table.Td>
                    <Table.Td>{formatNumber(trade.price)}</Table.Td>
                    <Table.Td>{formatNumber(trade.quantity)}</Table.Td>
                    <Table.Td>{trade.buyer}</Table.Td>
                    <Table.Td>{trade.seller}</Table.Td>
                  </Table.Tr>
                );
              })}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}

      {filtered.length > 200 && (
        <Text size="sm" c="dimmed" mt="xs">
          Showing first 200 of {formatNumber(filtered.length)} trades in window
        </Text>
      )}
    </VisualizerCard>
  );
}
