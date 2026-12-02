import {
  ActionIcon,
  Badge,
  Group,
  MultiSelect,
  NumberInput,
  Select,
  Table,
  Text,
  TextInput,
  Tooltip,
} from '@mantine/core';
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

const CANONICAL_TYPES = new Set(['BUY', 'SELL', 'ERROR', 'INFO', 'WARNING', 'MISC']);
const TYPE_FILTER_OPTIONS = ['BUY', 'SELL', 'ERROR', 'INFO', 'WARNING', 'MISC'];

function strField(obj: Record<string, unknown>, key: string): string {
  const v = obj[key];
  if (v === undefined || v === null) {
    return '';
  }
  return String(v);
}

interface StrategyLogRow {
  timestamp: number;
  product: string;
  summary: string;
  type: string;
  desc: string;
  id: string;
  raw: string;
}

function parseLogLine(timestamp: number, rawLine: string): StrategyLogRow | null {
  const raw = rawLine;
  const trimmed = rawLine.trim();
  if (!trimmed) {
    return null;
  }

  try {
    const parsed: unknown = JSON.parse(trimmed);
    if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {
        timestamp,
        product: '',
        summary: '',
        type: 'MISC',
        desc: '',
        id: 'parse error',
        raw,
      };
    }
    const obj = parsed as Record<string, unknown>;
    const upperType = strField(obj, 'type').toUpperCase();
    const type = upperType && CANONICAL_TYPES.has(upperType) ? upperType : 'MISC';
    const idVal = strField(obj, 'id');
    const id = idVal ? idVal : 'misc';
    return {
      timestamp,
      product: strField(obj, 'product'),
      summary: strField(obj, 'summary'),
      type,
      desc: strField(obj, 'desc'),
      id,
      raw,
    };
  } catch {
    return {
      timestamp,
      product: '',
      summary: '',
      type: 'MISC',
      desc: '',
      id: 'parse error',
      raw,
    };
  }
}

function badgeColorForType(t: string): string {
  switch (t) {
    case 'BUY':
      return 'green';
    case 'SELL':
      return 'red';
    case 'ERROR':
      return 'red';
    case 'WARNING':
      return 'yellow';
    case 'INFO':
      return 'blue';
    default:
      return 'gray';
  }
}

export function StrategyLogCard(): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();
  const logTexts = algorithm.lambdaLogTexts ?? [];
  const zoomLink = useZoomLink();
  const panelZoomId = useId();

  const allRows = useMemo(() => {
    const rows: StrategyLogRow[] = [];
    for (const { timestamp, text } of logTexts) {
      const lines = text.split('\n');
      for (const line of lines) {
        const row = parseLogLine(timestamp, line);
        if (row) {
          rows.push(row);
        }
      }
    }
    return rows;
  }, [logTexts]);

  const domain = useMemo(() => {
    if (allRows.length === 0) {
      return { xMin: 0, xMax: 1 };
    }
    let xMin = Infinity;
    let xMax = -Infinity;
    for (const r of allRows) {
      xMin = Math.min(xMin, r.timestamp);
      xMax = Math.max(xMax, r.timestamp);
    }
    if (xMin === xMax) {
      xMax = xMin + 1;
    }
    return { xMin, xMax };
  }, [allRows]);

  const products = useMemo(
    () => [...new Set(allRows.map(r => r.product).filter(Boolean))].sort(),
    [allRows],
  );

  const [filterProduct, setFilterProduct] = useState<string | null>(null);
  const [filterTypes, setFilterTypes] = useState<string[]>([]);
  const [filterId, setFilterId] = useState('');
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

  const filterIdLower = filterId.trim().toLowerCase();

  const filtered = useMemo(() => {
    return allRows.filter(e => {
      if (filterProduct && e.product !== filterProduct) {
        return false;
      }
      if (filterTypes.length > 0 && !filterTypes.includes(e.type)) {
        return false;
      }
      if (filterIdLower && !e.id.toLowerCase().includes(filterIdLower)) {
        return false;
      }
      if (e.timestamp < tsFromNum) {
        return false;
      }
      if (e.timestamp > tsToNum) {
        return false;
      }
      return true;
    });
  }, [allRows, filterProduct, filterTypes, filterIdLower, tsFromNum, tsToNum]);

  const tradeLike = filtered.filter(e => e.type === 'BUY' || e.type === 'SELL');
  const display = filtered.slice(0, 300);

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

  if (allRows.length === 0) {
    return null;
  }

  return (
    <VisualizerCard title="Strategy Debug Log">
      <Group mb="xs" gap="sm" wrap="wrap" align="flex-end">
        <Select
          size="xs"
          placeholder="All products"
          data={products}
          value={filterProduct}
          onChange={setFilterProduct}
          clearable
          style={{ width: 200 }}
        />
        <MultiSelect
          size="xs"
          placeholder="All types"
          data={TYPE_FILTER_OPTIONS}
          value={filterTypes}
          onChange={setFilterTypes}
          clearable
          style={{ width: 220 }}
        />
        <TextInput
          size="xs"
          label="Id contains"
          value={filterId}
          onChange={e => setFilterId(e.currentTarget.value)}
          style={{ width: 160 }}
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
        <Badge color="blue" variant="light">
          {tradeLike.length} BUY/SELL rows
        </Badge>
        <Badge color="gray" variant="light">
          {filtered.length} total rows
        </Badge>
      </Group>

      <TimestampZoomStrip
        xMin={domain.xMin}
        xMax={domain.xMax}
        start={zoomPct.start}
        end={zoomPct.end}
        onDataZoom={handleStripZoom}
      />

      <Table.ScrollContainer minWidth={720} mt="sm">
        <Table withColumnBorders horizontalSpacing={8} verticalSpacing={2} striped>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Timestamp</Table.Th>
              <Table.Th>Product</Table.Th>
              <Table.Th>Summary</Table.Th>
              <Table.Th>Type</Table.Th>
              <Table.Th>Desc</Table.Th>
              <Table.Th>Id</Table.Th>
              <Table.Th>Raw</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {display.map((entry, i) => (
              <Table.Tr key={i}>
                <Table.Td>
                  <Text size="xs">{formatNumber(entry.timestamp)}</Text>
                </Table.Td>
                <Table.Td>
                  <Text size="xs">{entry.product}</Text>
                </Table.Td>
                <Table.Td>
                  <Text size="xs" lineClamp={2} style={{ maxWidth: 200 }}>
                    {entry.summary}
                  </Text>
                </Table.Td>
                <Table.Td>
                  <Badge size="xs" color={badgeColorForType(entry.type)}>
                    {entry.type}
                  </Badge>
                </Table.Td>
                <Table.Td>
                  <Text size="xs" lineClamp={2} style={{ maxWidth: 220 }}>
                    {entry.desc}
                  </Text>
                </Table.Td>
                <Table.Td>
                  <Text size="xs">{entry.id}</Text>
                </Table.Td>
                <Table.Td>
                  <Text size="xs" lineClamp={1} style={{ maxWidth: 280 }}>
                    {entry.raw}
                  </Text>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>

      {filtered.length > 300 && (
        <Text size="sm" c="dimmed" mt="xs">
          Showing first 300 of {formatNumber(filtered.length)} rows
        </Text>
      )}
    </VisualizerCard>
  );
}
