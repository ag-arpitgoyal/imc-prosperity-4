import { Slider, SliderProps, Text } from '@mantine/core';
import { ReactNode, useEffect, useMemo, useState } from 'react';
import { AlgorithmDataRow } from '../../models.ts';
import { formatNumber } from '../../utils/format.ts';
import { TimestampDetail } from './TimestampDetail.tsx';
import { VisualizerCard } from './VisualizerCard.tsx';
import { useVisualizerRouteVisibility } from './VisualizerRouteVisibilityContext.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export function TimestampsCard(): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();
  const { isRouteVisible } = useVisualizerRouteVisibility();

  const { marks, rowsByTimestamp, timestampMax, timestampMin, timestampStep } = useMemo(() => {
    const byTimestamp: Record<number, AlgorithmDataRow> = {};
    for (const row of algorithm.data) {
      byTimestamp[row.state.timestamp] = row;
    }

    const min = algorithm.data[0].state.timestamp;
    const max = algorithm.data[algorithm.data.length - 1].state.timestamp;
    const step = algorithm.data[1].state.timestamp - algorithm.data[0].state.timestamp;

    const sliderMarks: SliderProps['marks'] = [];
    for (let i = min; i < max; i += (max + 100) / 4) {
      sliderMarks.push({
        value: i,
        label: formatNumber(i),
      });
    }

    return {
      rowsByTimestamp: byTimestamp,
      timestampMin: min,
      timestampMax: max,
      timestampStep: step,
      marks: sliderMarks,
    };
  }, [algorithm]);

  const [timestamp, setTimestamp] = useState(timestampMin);

  useEffect(() => {
    setTimestamp(timestampMin);
  }, [timestampMin]);

  useEffect(() => {
    if (!isRouteVisible) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key === 'ArrowLeft') {
        setTimestamp(current => (current === timestampMin ? current : current - timestampStep));
      } else if (event.key === 'ArrowRight') {
        setTimestamp(current => (current === timestampMax ? current : current + timestampStep));
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isRouteVisible, timestampMax, timestampMin, timestampStep]);

  return (
    <VisualizerCard title="Timestamps">
      <Slider
        min={timestampMin}
        max={timestampMax}
        step={timestampStep}
        marks={marks}
        label={value => `Timestamp ${formatNumber(value)}`}
        value={timestamp}
        onChange={setTimestamp}
        mb="lg"
      />

      {rowsByTimestamp[timestamp] ? (
        <TimestampDetail row={rowsByTimestamp[timestamp]} />
      ) : (
        <Text>No logs found for timestamp {formatNumber(timestamp)}</Text>
      )}
    </VisualizerCard>
  );
}
