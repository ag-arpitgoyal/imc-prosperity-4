import { ActionIcon, Group, Tooltip } from '@mantine/core';
import { IconDownload, IconEye, IconEyeOff, IconFileTypeCsv, IconLink, IconLinkOff, IconRefresh } from '@tabler/icons-react';
import * as echarts from 'echarts';
import EChartsReact from 'echarts-for-react';
import type { Options as HighchartsOptions, SeriesOptionsType } from 'highcharts';
import { ReactNode, useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { useActualColorScheme } from '../../hooks/use-actual-color-scheme.ts';
import { formatNumber } from '../../utils/format.ts';
import { getThemeColors, type ThemeColors } from './echartsTheme.ts';
import { VisualizerCard } from './VisualizerCard.tsx';
import { useVisualizerRouteVisibility } from './VisualizerRouteVisibilityContext.tsx';
import { useZoomLink } from './zoom-link/ZoomLinkContext.tsx';
import { clampZoomWindow, type ZoomWindow } from './zoom-link/zoomRange.ts';

// ECharts default 10-color palette. Highcharts series authored with
// `colorIndex: 0..9` map 1:1 onto this array so charts keep the same colors
// they had before the library swap.
const PALETTE: readonly string[] = [
  '#5470c6',
  '#91cc75',
  '#fac858',
  '#ee6666',
  '#73c0de',
  '#3ba272',
  '#fc8452',
  '#9a60b4',
  '#ea7ccc',
  '#546fc6',
];

// Chart height in pixels. Matches the value the Highcharts version used.
const CHART_HEIGHT = 400;
const DATA_ZOOM_THROTTLE_MS = 100;

function extractDataZoomPayload(payload: unknown): ZoomWindow | null {
  if (payload === null || payload === undefined || typeof payload !== 'object') {
    return null;
  }
  const p = payload as { batch?: Array<{ start?: number; end?: number }>; start?: number; end?: number };
  if (Array.isArray(p.batch) && p.batch.length > 0) {
    const b = p.batch[0];
    if (typeof b.start === 'number' && typeof b.end === 'number') {
      return clampZoomWindow(b.start, b.end);
    }
  }
  if (typeof p.start === 'number' && typeof p.end === 'number') {
    return clampZoomWindow(p.start, p.end);
  }
  return null;
}

function readCurrentDataZoomPercent(inst: echarts.ECharts): ZoomWindow | null {
  const opt = inst.getOption() as { dataZoom?: unknown };
  const dz = opt.dataZoom;
  if (dz === undefined || dz === null) {
    return null;
  }
  const arr = Array.isArray(dz) ? dz : [dz];
  for (const item of arr) {
    if (item && typeof item === 'object') {
      const o = item as { start?: number; end?: number };
      if (typeof o.start === 'number' && typeof o.end === 'number') {
        return clampZoomWindow(o.start, o.end);
      }
    }
  }
  return null;
}

function readPlotStatesFromChart(inst: echarts.ECharts, series: SeriesOptionsType[]): Record<string, boolean> {
  const opt = inst.getOption() as { legend?: unknown; series?: unknown };
  const selected: Record<string, boolean> = {};
  const leg = opt.legend;
  const legArr = Array.isArray(leg) ? leg : leg ? [leg] : [];
  for (const item of legArr) {
    if (item && typeof item === 'object' && 'selected' in item) {
      const s = (item as { selected?: Record<string, boolean> }).selected;
      if (s) {
        Object.assign(selected, s);
      }
    }
  }
  if (Object.keys(selected).length > 0) {
    return selected;
  }
  const out: Record<string, boolean> = {};
  for (const s of series) {
    const h = s as { name?: string; visible?: boolean };
    if (h.name) {
      out[h.name] = h.visible !== false;
    }
  }
  return out;
}

function zoomWindowsClose(a: ZoomWindow, b: ZoomWindow, epsilon = 0.05): boolean {
  return Math.abs(a.start - b.start) <= epsilon && Math.abs(a.end - b.end) <= epsilon;
}

type HighchartsSeries = SeriesOptionsType & {
  data?: unknown;
  color?: string;
  colorIndex?: number;
  dashStyle?: string;
  lineWidth?: number;
  marker?: {
    symbol?: string;
    radius?: number;
    lineWidth?: number;
    lineColor?: string;
  };
  visible?: boolean;
  yAxis?: number;
  tooltip?: { pointFormat?: string };
};

interface ConvertedSeries {
  series: echarts.SeriesOption[];
  hiddenNames: string[];
  // Per-series Highcharts `pointFormat` templates, keyed by series name, so the
  // shared axis-tooltip formatter can render the custom text for those series.
  pointFormats: Record<string, string>;
}

function mapSymbol(symbol: string | undefined): { symbol?: string; rotate?: number } {
  if (!symbol) {
    return {};
  }
  if (symbol === 'square') {
    return { symbol: 'rect' };
  }
  if (symbol === 'triangle-down') {
    return { symbol: 'triangle', rotate: 180 };
  }
  // 'circle', 'triangle', 'diamond' all exist in ECharts under the same name.
  return { symbol };
}

function convertSeries(input: SeriesOptionsType[]): ConvertedSeries {
  const hiddenNames: string[] = [];
  const pointFormats: Record<string, string> = {};
  const series: echarts.SeriesOption[] = [];

  for (const raw of input) {
    const s = raw as HighchartsSeries;
    const hcType = (s as { type?: string }).type ?? 'line';
    const echartsType: 'line' | 'bar' | 'scatter' =
      hcType === 'column' ? 'bar' : hcType === 'scatter' ? 'scatter' : 'line';

    const out: Record<string, unknown> = {
      type: echartsType,
      name: s.name,
      data: (s.data ?? []) as unknown,
    };

    const resolvedColor = s.color ?? (s.colorIndex !== undefined ? PALETTE[s.colorIndex % PALETTE.length] : undefined);

    if (resolvedColor) {
      out.itemStyle = { color: resolvedColor };
      out.lineStyle = { color: resolvedColor };
    }

    if (s.dashStyle === 'Dash') {
      out.lineStyle = { ...(out.lineStyle as object | undefined), type: 'dashed' };
    } else if (s.dashStyle === 'Dot') {
      out.lineStyle = { ...(out.lineStyle as object | undefined), type: 'dotted' };
    }

    if (typeof s.lineWidth === 'number') {
      out.lineStyle = { ...(out.lineStyle as object | undefined), width: s.lineWidth };
    }

    const { symbol, rotate } = mapSymbol(s.marker?.symbol);
    if (echartsType === 'line') {
      // Line charts in the old Highcharts build showed markers only if a
      // symbol was explicitly set (data-density was too high otherwise). We
      // preserve that behavior here so nothing looks noisier than before.
      if (symbol) {
        out.symbol = symbol;
        if (rotate !== undefined) {
          out.symbolRotate = rotate;
        }
        out.showSymbol = true;
      } else {
        out.showSymbol = false;
      }
      out.smooth = false;
      out.sampling = 'lttb'; // keep renders fast for 10k+ point lines
    } else if (echartsType === 'scatter') {
      if (symbol) {
        out.symbol = symbol;
        if (rotate !== undefined) {
          out.symbolRotate = rotate;
        }
      }
      out.symbolSize = s.marker?.radius ? s.marker.radius * 2 : 8;
    } else {
      // bar
      out.barCategoryGap = '10%';
    }

    if (s.marker && (s.marker.lineColor || s.marker.lineWidth)) {
      out.itemStyle = {
        ...(out.itemStyle as object | undefined),
        borderColor: s.marker.lineColor,
        borderWidth: s.marker.lineWidth,
      };
    }

    if (typeof s.yAxis === 'number') {
      out.yAxisIndex = s.yAxis;
    }

    if (s.visible === false && s.name) {
      hiddenNames.push(s.name);
    }

    if (s.tooltip?.pointFormat && s.name) {
      pointFormats[s.name] = s.tooltip.pointFormat;
    }

    series.push(out as echarts.SeriesOption);
  }

  return { series, hiddenNames, pointFormats };
}

function convertYAxis(
  hcYAxis: HighchartsOptions['yAxis'],
  propMin: number | undefined,
  propMax: number | undefined,
  theme: ThemeColors,
  seriesMaxAxisIndex: number,
): Record<string, unknown>[] {
  const makeAxisBase = (opposite: boolean): Record<string, unknown> => ({
    type: 'value',
    scale: true,
    position: opposite ? 'right' : 'left',
    axisLine: { show: true, lineStyle: { color: theme.axis } },
    axisTick: { lineStyle: { color: theme.axis } },
    axisLabel: { color: theme.muted, formatter: (v: number) => formatNumber(v) },
    splitLine: { lineStyle: { color: theme.grid } },
    nameTextStyle: { color: theme.muted },
  });

  const fromHc = (
    a: Record<string, unknown> | undefined,
    index: number,
    defaultOpposite: boolean,
  ): Record<string, unknown> => {
    const src = (a ?? {}) as {
      opposite?: boolean;
      min?: number;
      max?: number;
      title?: { text?: string };
      allowDecimals?: boolean;
    };
    const base = makeAxisBase(src.opposite ?? defaultOpposite);
    const merged: Record<string, unknown> = {
      ...base,
      min: src.min ?? (index === 0 ? propMin : undefined),
      max: src.max ?? (index === 0 ? propMax : undefined),
      name: src.title?.text,
    };
    if (src.allowDecimals === false) {
      merged.minInterval = 1;
    }
    return merged;
  };

  const axes: Record<string, unknown>[] = [];
  if (Array.isArray(hcYAxis)) {
    hcYAxis.forEach((a, i) => axes.push(fromHc(a as Record<string, unknown>, i, i > 0)));
  } else if (hcYAxis) {
    axes.push(fromHc(hcYAxis as Record<string, unknown>, 0, false));
  } else {
    axes.push(fromHc(undefined, 0, false));
  }

  // Ensure the axis array is long enough for every `yAxisIndex` referenced by a
  // series, otherwise ECharts throws and the chart renders blank.
  while (axes.length <= seriesMaxAxisIndex) {
    axes.push(fromHc(undefined, axes.length, axes.length > 0));
  }

  return axes;
}

interface ChartProps {
  title: string;
  options?: HighchartsOptions;
  series: SeriesOptionsType[];
  min?: number;
  max?: number;
}

export function Chart({ title, options, series, min, max }: ChartProps): ReactNode {
  const colorScheme = useActualColorScheme();
  const { activationToken, isRouteVisible } = useVisualizerRouteVisibility();
  const chartRef = useRef<EChartsReact>(null);
  const chartInstanceRef = useRef<echarts.ECharts | null>(null);
  const zoomLink = useZoomLink();
  const zoomLinkRef = useRef(zoomLink);
  zoomLinkRef.current = zoomLink;
  const zoomSourceId = useId();
  const [syncLinked, setSyncLinked] = useState<boolean>(false);
  const [allVisible, setAllVisible] = useState<boolean>(true);
  const [chartReady, setChartReady] = useState(false);
  const syncLinkedRef = useRef(syncLinked);
  syncLinkedRef.current = syncLinked;
  const pendingAppliedTimelineRef = useRef<ZoomWindow | null>(null);
  const pendingAppliedUntilRef = useRef(0);
  const ignoreIncomingTimelineUntilRef = useRef(0);

  const echartsOption = useMemo(() => {
    const theme = getThemeColors(colorScheme);
    const { series: echartsSeries, hiddenNames, pointFormats } = convertSeries(series);
    const maxYAxisIndex = echartsSeries.reduce<number>((acc, s) => {
      const idx = (s as { yAxisIndex?: number }).yAxisIndex ?? 0;
      return idx > acc ? idx : acc;
    }, 0);
    const yAxis = convertYAxis(options?.yAxis, min, max, theme, maxYAxisIndex);
    const legendSelected: Record<string, boolean> = {};
    for (const name of hiddenNames) {
      legendSelected[name] = false;
    }

    const tooltipFormatter = (raw: unknown): string => {
      const params = Array.isArray(raw) ? (raw as Array<Record<string, unknown>>) : [raw as Record<string, unknown>];
      if (params.length === 0) {
        return '';
      }
      const firstData = params[0].data as [number, number] | number | undefined;
      const ts = Array.isArray(firstData) ? firstData[0] : (params[0].axisValue as number);
      const rows: string[] = [
        `<div style="font-weight:600;margin-bottom:4px;color:${theme.text}">Timestamp ${formatNumber(ts)}</div>`,
      ];
      for (const p of params) {
        const marker = (p.marker as string | undefined) ?? '';
        const seriesName = (p.seriesName as string | undefined) ?? '';
        const d = p.data as [number, number] | number | undefined;
        const value = Array.isArray(d) ? d[1] : typeof d === 'number' ? d : 0;
        const pf = pointFormats[seriesName];
        if (pf) {
          const rendered = pf
            .replace(/\{point\.y\}/g, formatNumber(value))
            .replace(/\{point\.x\}/g, formatNumber(ts))
            .replace(/<br\s*\/?>$/i, '');
          rows.push(
            `<div style="display:flex;align-items:center;gap:6px;color:${theme.text}">${marker}<span>${seriesName}</span><span style="margin-left:auto;font-variant-numeric:tabular-nums">${rendered}</span></div>`,
          );
        } else {
          rows.push(
            `<div style="display:flex;align-items:center;gap:6px;color:${theme.text}">${marker}<span style="flex:1">${seriesName}</span><span style="font-variant-numeric:tabular-nums">${formatNumber(value)}</span></div>`,
          );
        }
      }
      return rows.join('');
    };

    const opt: echarts.EChartsOption = {
      backgroundColor: 'transparent',
      animation: false,
      textStyle: { color: theme.text },
      title: {
        text: title,
        left: 'center',
        top: 6,
        textStyle: { color: theme.text, fontSize: 13, fontWeight: 500 },
      },
      grid: {
        left: 64,
        right: 64,
        top: 58,
        bottom: 72,
        containLabel: false,
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: {
          type: 'cross',
          lineStyle: { color: theme.crosshair, opacity: 0.5 },
          crossStyle: { color: theme.crosshair, opacity: 0.4 },
          label: { backgroundColor: theme.tooltipBorder, color: theme.text },
        },
        backgroundColor: theme.tooltipBg,
        borderColor: theme.tooltipBorder,
        borderWidth: 1,
        padding: [8, 10],
        textStyle: { color: theme.text, fontSize: 12 },
        extraCssText: 'box-shadow:0 6px 18px rgba(0,0,0,0.22);',
        formatter: tooltipFormatter,
        confine: true,
      },
      legend: {
        top: 28,
        left: 'center',
        textStyle: { color: theme.muted },
        inactiveColor: theme.axis,
        selected: legendSelected,
        itemGap: 16,
        itemWidth: 14,
        itemHeight: 10,
      },
      xAxis: [
        {
          type: 'value',
          scale: true,
          name: 'Timestamp',
          nameLocation: 'middle',
          nameGap: 28,
          nameTextStyle: { color: theme.muted },
          axisLine: { show: true, lineStyle: { color: theme.axis } },
          axisTick: { lineStyle: { color: theme.axis } },
          axisLabel: { color: theme.muted, formatter: (v: number) => formatNumber(v) },
          splitLine: { show: false },
          min: 'dataMin',
          max: 'dataMax',
        },
      ],
      yAxis: yAxis as echarts.EChartsOption['yAxis'],
      dataZoom: [
        {
          type: 'inside',
          xAxisIndex: [0],
          // Smooth wheel / trackpad zoom centered on the cursor. `moveOnMouseMove`
          // enables click-drag to pan the zoomed view; the drag threshold is
          // ECharts-default so tiny accidental drags are ignored.
          zoomOnMouseWheel: true,
          moveOnMouseMove: true,
          moveOnMouseWheel: false,
          // 'none' keeps all source data available across zoom levels so line
          // endpoints don't jump when the zoom window crosses a bucket boundary
          // (the symptom we were chasing in Highcharts).
          filterMode: 'none',
          throttle: DATA_ZOOM_THROTTLE_MS,
          preventDefaultMouseMove: true,
          zoomLock: false,
        },
        {
          type: 'slider',
          xAxisIndex: [0],
          height: 22,
          bottom: 12,
          borderColor: theme.axis,
          backgroundColor: theme.sliderBg,
          fillerColor: theme.sliderFiller,
          handleSize: 18,
          handleStyle: { color: theme.accent, borderColor: theme.accent },
          moveHandleSize: 5,
          moveHandleStyle: { color: theme.accent, opacity: 0.6 },
          dataBackground: {
            lineStyle: { color: theme.grid, width: 1 },
            areaStyle: { color: theme.grid, opacity: 0.6 },
          },
          selectedDataBackground: {
            lineStyle: { color: theme.accent, width: 1 },
            areaStyle: { color: theme.accent, opacity: 0.3 },
          },
          textStyle: { color: theme.muted },
          labelFormatter: (v: number) => formatNumber(v),
          realtime: true,
          throttle: DATA_ZOOM_THROTTLE_MS,
          brushSelect: false,
        },
      ],
      series: echartsSeries,
    };

    return opt;
  }, [colorScheme, title, options, series, min, max]);

  useEffect(() => {
    if (!zoomLink || !chartReady) {
      return;
    }
    const inst = chartInstanceRef.current;
    if (!inst) {
      return;
    }

    if (!syncLinked) {
      pendingAppliedTimelineRef.current = null;
      pendingAppliedUntilRef.current = 0;
      ignoreIncomingTimelineUntilRef.current = 0;
      zoomLink.leavePool(zoomSourceId);
      return;
    }

    const existingSnapshot = zoomLink.getSnapshot();
    if (existingSnapshot.memberCount > 0) {
      ignoreIncomingTimelineUntilRef.current = performance.now() + 150;
    }

    const timeline = readCurrentDataZoomPercent(inst) ?? { start: 0, end: 100 };
    const plots = readPlotStatesFromChart(inst, series);
    const handlers = {
      onTimeline: (z: ZoomWindow): void => {
        const c = chartInstanceRef.current;
        if (!c) {
          return;
        }
        pendingAppliedTimelineRef.current = z;
        pendingAppliedUntilRef.current = performance.now() + 150;
        c.dispatchAction({ type: 'dataZoom', start: z.start, end: z.end });
      },
      onPlots: (p: Record<string, boolean>): void => {
        const c = chartInstanceRef.current;
        if (!c) {
          return;
        }
        const names = new Set(
          series.map(s => (s as { name?: string }).name).filter((n): n is string => Boolean(n)),
        );
        const selected: Record<string, boolean> = {};
        for (const [k, v] of Object.entries(p)) {
          if (names.has(k)) {
            selected[k] = v;
          }
        }
        if (Object.keys(selected).length > 0) {
          c.dispatchAction({ type: 'legendSelect', selected });
        }
      },
    };

    zoomLink.joinPool(
      zoomSourceId,
      { timeline: clampZoomWindow(timeline.start, timeline.end), plots },
      handlers,
    );

    const onDataZoom = (e: unknown): void => {
      const api = zoomLinkRef.current;
      if (!syncLinkedRef.current || !api) {
        return;
      }
      const ex = extractDataZoomPayload(e);
      if (!ex) {
        return;
      }
      const now = performance.now();
      const pending = pendingAppliedTimelineRef.current;
      if (pending) {
        if (zoomWindowsClose(ex, pending)) {
          pendingAppliedTimelineRef.current = null;
          pendingAppliedUntilRef.current = 0;
          return;
        }
        if (now <= pendingAppliedUntilRef.current) {
          return;
        }
        pendingAppliedTimelineRef.current = null;
        pendingAppliedUntilRef.current = 0;
      }
      if (now <= ignoreIncomingTimelineUntilRef.current) {
        return;
      }
      api.publishTimeline(zoomSourceId, ex);
    };

    const onLegendSelect = (e: unknown): void => {
      const api = zoomLinkRef.current;
      if (!syncLinkedRef.current || !api) {
        return;
      }
      const p = e as { selected?: Record<string, boolean> };
      if (p.selected) {
        api.publishPlots(zoomSourceId, p.selected);
      }
    };

    inst.on('dataZoom', onDataZoom as never);
    inst.on('legendselectchanged', onLegendSelect as never);

    return () => {
      pendingAppliedTimelineRef.current = null;
      pendingAppliedUntilRef.current = 0;
      ignoreIncomingTimelineUntilRef.current = 0;
      inst.off('dataZoom', onDataZoom as never);
      inst.off('legendselectchanged', onLegendSelect as never);
      zoomLink.leavePool(zoomSourceId);
    };
  }, [syncLinked, zoomLink, zoomSourceId, chartReady, series]);

  const onChartReady = useCallback(
    (inst: echarts.ECharts): void => {
      chartInstanceRef.current = inst;
      setChartReady(true);
      const dom = inst.getDom();
      const handler = (): void => {
        const api = zoomLinkRef.current;
        if (api && syncLinkedRef.current) {
          api.publishTimeline(zoomSourceId, { start: 0, end: 100 });
        } else {
          inst.dispatchAction({ type: 'dataZoom', start: 0, end: 100 });
        }
      };
      dom.addEventListener('dblclick', handler);
    },
    [zoomSourceId],
  );

  useEffect(() => {
    return () => {
      setChartReady(false);
      chartInstanceRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!chartReady) {
      return;
    }
    const inst = chartInstanceRef.current;
    if (!inst) {
      return;
    }
    const dom = inst.getDom();
    const wrapper = dom.parentElement;
    if (!wrapper) {
      return;
    }
    let lastWidth = wrapper.clientWidth;
    let lastHeight = wrapper.clientHeight;
    const observer = new ResizeObserver(() => {
      const width = wrapper.clientWidth;
      const height = wrapper.clientHeight;
      if (width <= 0 || height <= 0) {
        return;
      }
      if (width === lastWidth && height === lastHeight) {
        return;
      }
      lastWidth = width;
      lastHeight = height;
      inst.resize({ width, height });
    });
    observer.observe(wrapper);
    return () => {
      observer.disconnect();
    };
  }, [chartReady]);

  useEffect(() => {
    if (!isRouteVisible) {
      return;
    }
    const inst = chartInstanceRef.current;
    if (!inst) {
      return;
    }
    inst.resize();
  }, [activationToken, isRouteVisible]);

  const handleResetZoom = useCallback((): void => {
    const inst = chartRef.current?.getEchartsInstance();
    if (!inst) {
      return;
    }
    const api = zoomLinkRef.current;
    if (api && syncLinkedRef.current) {
      api.publishTimeline(zoomSourceId, { start: 0, end: 100 });
    } else {
      inst.dispatchAction({ type: 'dataZoom', start: 0, end: 100 });
    }
  }, [zoomSourceId]);

  const handleCsvExport = useCallback((): void => {
    const rows: string[] = [];
    for (const s of series) {
      const h = s as HighchartsSeries;
      const data = (h.data ?? []) as Array<[number, number]>;
      rows.push(`\n${h.name ?? ''}`);
      rows.push('timestamp,value');
      for (const point of data) {
        if (Array.isArray(point)) {
          rows.push(`${point[0]},${point[1]}`);
        }
      }
    }
    const blob = new Blob([rows.join('\n')], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${title.replace(/[^a-zA-Z0-9]/g, '_')}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }, [series, title]);

  const handlePngExport = useCallback((): void => {
    const inst = chartRef.current?.getEchartsInstance();
    if (!inst) {
      return;
    }
    const dataUrl = inst.getDataURL({
      type: 'png',
      pixelRatio: 2,
      backgroundColor: colorScheme === 'dark' ? '#0d1117' : '#ffffff',
    });
    const link = document.createElement('a');
    link.href = dataUrl;
    link.download = `${title.replace(/[^a-zA-Z0-9]/g, '_')}.png`;
    document.body.appendChild(link);
    link.click();
    link.remove();
  }, [title, colorScheme]);

  const handleToggleAll = useCallback((): void => {
    const inst = chartRef.current?.getEchartsInstance();
    if (!inst) return;

    const seriesNames = series
      .map(s => (s as { name?: string }).name)
      .filter((n): n is string => Boolean(n));

    if (allVisible) {
      for (const name of seriesNames) {
        inst.dispatchAction({ type: 'legendUnSelect', name });
      }
    } else {
      inst.dispatchAction({ type: 'legendAllSelect' });
    }
    setAllVisible(v => !v);
  }, [series, allVisible]);

  return (
    <VisualizerCard p={0}>
      <Group justify="flex-end" gap={4} px={10} pt={6} pb={0}>
        <Tooltip label={allVisible ? 'Hide all series' : 'Show all series'} withArrow>
          <ActionIcon variant="subtle" color="gray" onClick={handleToggleAll} aria-label="Toggle all series">
            {allVisible ? <IconEyeOff size={16} /> : <IconEye size={16} />}
          </ActionIcon>
        </Tooltip>
        <Tooltip label={syncLinked ? 'Unlink zoom from other charts' : 'Link zoom with other linked charts'} withArrow>
          <ActionIcon
            variant={syncLinked ? 'filled' : 'subtle'}
            color={syncLinked ? 'blue' : 'gray'}
            onClick={() => setSyncLinked(v => !v)}
            aria-label="Toggle zoom sync"
          >
            {syncLinked ? <IconLink size={16} /> : <IconLinkOff size={16} />}
          </ActionIcon>
        </Tooltip>
        <Tooltip label="Reset zoom (double-click)" withArrow>
          <ActionIcon variant="subtle" color="gray" onClick={handleResetZoom} aria-label="Reset zoom">
            <IconRefresh size={16} />
          </ActionIcon>
        </Tooltip>
        <Tooltip label="Download PNG" withArrow>
          <ActionIcon variant="subtle" color="gray" onClick={handlePngExport} aria-label="Download PNG">
            <IconDownload size={16} />
          </ActionIcon>
        </Tooltip>
        <Tooltip label="Download CSV" withArrow>
          <ActionIcon variant="subtle" color="gray" onClick={handleCsvExport} aria-label="Download CSV">
            <IconFileTypeCsv size={16} />
          </ActionIcon>
        </Tooltip>
      </Group>
      <EChartsReact
        ref={chartRef}
        option={echartsOption}
        style={{ height: CHART_HEIGHT, width: '100%' }}
        notMerge={true}
        lazyUpdate={true}
        onChartReady={onChartReady}
        opts={{ renderer: 'canvas' }}
      />
    </VisualizerCard>
  );
}
