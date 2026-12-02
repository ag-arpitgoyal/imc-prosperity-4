import { Button, Group } from '@mantine/core';
import { IconDownload } from '@tabler/icons-react';
import { ReactNode } from 'react';
import { exportActivityLogsCsv, exportTradeHistoryCsv } from '../../utils/csv-export.ts';
import { VisualizerCard } from './VisualizerCard.tsx';
import { useVisualizerWorkspaceAlgorithm } from './VisualizerWorkspaceContext.tsx';

export function ExportButtons(): ReactNode {
  const algorithm = useVisualizerWorkspaceAlgorithm();

  const hasTradeHistory = algorithm.tradeHistory && algorithm.tradeHistory.length > 0;

  return (
    <VisualizerCard title="Export Data">
      <Group>
        <Button
          variant="outline"
          size="xs"
          leftSection={<IconDownload size={14} />}
          onClick={() => exportActivityLogsCsv(algorithm)}
        >
          Activity Logs (CSV)
        </Button>
        {hasTradeHistory && (
          <Button
            variant="outline"
            size="xs"
            leftSection={<IconDownload size={14} />}
            onClick={() => exportTradeHistoryCsv(algorithm)}
          >
            Trade History (CSV)
          </Button>
        )}
      </Group>
    </VisualizerCard>
  );
}
