import * as echarts from 'echarts';
import EChartsReact from 'echarts-for-react';
import { ReactNode, useCallback, useEffect, useMemo, useRef } from 'react';
import { useActualColorScheme } from '../../../hooks/use-actual-color-scheme.ts';
import { formatNumber } from '../../../utils/format.ts';
import { getThemeColors } from '../echartsTheme.ts';
import { useVisualizerRouteVisibility } from '../VisualizerRouteVisibilityContext.tsx';

const STRIP_HEIGHT = 40;

function extractDataZoom(payload: unknown): { start: number; end: number } | null {
  if (payload === null || payload === undefined || typeof payload !== 'object') {
    return null;
  }
  const p = payload as { batch?: Array<{ start?: number; end?: number }>; start?: number; end?: number };
  if (Array.isArray(p.batch) && p.batch.length > 0) {
    const b = p.batch[0];
    if (typeof b.start === 'number' && typeof b.end === 'number') {
      return { start: b.start, end: b.end };
    }
  }
  if (typeof p.start === 'number' && typeof p.end === 'number') {
    return { start: p.start, end: p.end };
  }
  return null;
}

export interface TimestampZoomStripProps {
  xMin: number;
  xMax: number;
  start: number;
  end: number;
  onDataZoom: (start: number, end: number) => void;
}

export function TimestampZoomStrip({ xMin, xMax, start, end, onDataZoom }: TimestampZoomStripProps): ReactNode {
  const colorScheme = useActualColorScheme();
  const { activationToken, isRouteVisible } = useVisualizerRouteVisibility();
  const chartRef = useRef<EChartsReact>(null);
  const applyingFromProps = useRef(false);

  const theme = getThemeColors(colorScheme);

  const chartOption = useMemo((): echarts.EChartsOption => {
    return {
      backgroundColor: 'transparent',
      animation: false,
      grid: { left: 8, right: 8, top: 2, bottom: 26, containLabel: false },
      xAxis: [
        {
          type: 'value',
          min: xMin,
          max: xMax,
          show: false,
        },
      ],
      yAxis: [{ type: 'value', show: false, min: 0, max: 1 }],
      series: [
        {
          type: 'line',
          data: [
            [xMin, 0.5],
            [xMax, 0.5],
          ],
          lineStyle: { opacity: 0 },
          symbol: 'none',
          showSymbol: false,
          silent: true,
        },
      ],
      dataZoom: [
        {
          type: 'inside',
          xAxisIndex: [0],
          zoomOnMouseWheel: true,
          moveOnMouseMove: true,
          moveOnMouseWheel: false,
          filterMode: 'none',
          throttle: 0,
          start,
          end,
        },
        {
          type: 'slider',
          xAxisIndex: [0],
          start,
          end,
          height: 22,
          bottom: 4,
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
          throttle: 0,
          brushSelect: false,
        },
      ],
    };
  }, [xMin, xMax, start, end, theme]);

  useEffect(() => {
    const inst = chartRef.current?.getEchartsInstance();
    if (!inst) {
      return;
    }
    applyingFromProps.current = true;
    inst.dispatchAction({ type: 'dataZoom', start, end });
    requestAnimationFrame(() => {
      applyingFromProps.current = false;
    });
  }, [start, end]);

  useEffect(() => {
    const inst = chartRef.current?.getEchartsInstance();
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
  }, []);

  useEffect(() => {
    if (!isRouteVisible) {
      return;
    }
    const inst = chartRef.current?.getEchartsInstance();
    if (!inst) {
      return;
    }
    inst.resize();
  }, [activationToken, isRouteVisible]);

  const onChartReady = useCallback(
    (inst: echarts.ECharts): void => {
      inst.on('dataZoom', (e: unknown) => {
        if (applyingFromProps.current) {
          return;
        }
        const z = extractDataZoom(e);
        if (z) {
          onDataZoom(z.start, z.end);
        }
      });
    },
    [onDataZoom],
  );

  return (
    <EChartsReact
      ref={chartRef}
      option={chartOption}
      style={{ height: STRIP_HEIGHT, width: '100%' }}
      notMerge={false}
      lazyUpdate={true}
      onChartReady={onChartReady}
      opts={{ renderer: 'canvas' }}
    />
  );
}
