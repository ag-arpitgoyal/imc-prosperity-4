import { Group, Text } from '@mantine/core';
import { Dropzone, FileRejection } from '@mantine/dropzone';
import { IconUpload } from '@tabler/icons-react';
import { ReactNode, useCallback, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ErrorAlert } from '../../components/ErrorAlert.tsx';
import { useAsync } from '../../hooks/use-async.ts';
import { useStore } from '../../store.ts';
import { mergeAlgorithms, parseAlgorithmLogs, parseMetricsJson } from '../../utils/algorithm.tsx';
import { deriveWorkspaceLabelFromFilename } from '../../utils/format.ts';
import { HomeCard } from './HomeCard.tsx';

function DropzoneContent(): ReactNode {
  return (
    <Group justify="center" gap="xl" style={{ minHeight: 80, pointerEvents: 'none' }}>
      <IconUpload size={40}></IconUpload>
      <Text size="xl" inline={true}>
        Drag files here or click to select (supports multiple days + metrics.json)
      </Text>
    </Group>
  );
}

function readFileAsText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener('load', () => resolve(reader.result as string));
    reader.addEventListener('error', () => reject(new Error(`Failed to read ${file.name}`)));
    reader.readAsText(file);
  });
}

export function LoadFromFile(): ReactNode {
  const navigate = useNavigate();

  const [error, setError] = useState<Error>();

  const addRunHistory = useStore(state => state.addRunHistory);

  const onDrop = useAsync(async (files: File[]) => {
    setError(undefined);

    const logFiles = files.filter(f => !f.name.endsWith('metrics.json'));
    const metricsFiles = files.filter(f => f.name.endsWith('metrics.json'));

    const algorithms = await Promise.all(
      logFiles.map(async file => {
        const text = await readFileAsText(file);
        return parseAlgorithmLogs(text);
      }),
    );

    const merged = mergeAlgorithms(algorithms);

    if (metricsFiles.length > 0) {
      const metricsText = await readFileAsText(metricsFiles[0]);
      merged.metrics = parseMetricsJson(metricsText);
    }

    const state = useStore.getState();
    const workspaceId = state.pendingWorkspaceId ?? state.activeWorkspaceId ?? state.createWorkspace({ activate: true });
    const suggestedLabel = deriveWorkspaceLabelFromFilename(logFiles[0]?.name);
    state.setWorkspaceAlgorithm(workspaceId, merged, suggestedLabel);
    state.clearWorkspaceComparisonRuns(workspaceId);
    state.activateWorkspace(workspaceId);
    state.markPendingWorkspace(null);

    let finalPnl = 0;
    const pnlByProduct: Record<string, number> = {};
    if (merged.activityLogs.length > 0) {
      const lastTs = merged.activityLogs[merged.activityLogs.length - 1].timestamp;
      for (let i = merged.activityLogs.length - 1; i >= 0 && merged.activityLogs[i].timestamp === lastTs; i--) {
        const row = merged.activityLogs[i];
        finalPnl += row.profitLoss;
        pnlByProduct[row.product] = row.profitLoss;
      }
    }

    addRunHistory({
      id: Date.now().toString(),
      filename: logFiles.map(f => f.name).join(', '),
      loadedAt: new Date().toISOString(),
      finalPnl,
      pnlByProduct,
      tickCount: merged.metrics?.tickCount,
      metrics: merged.metrics,
    });

    navigate('/visualizer');
  });

  const onReject = useCallback((rejections: FileRejection[]) => {
    const messages: string[] = [];

    for (const rejection of rejections) {
      const errorType = {
        'file-invalid-type': 'Invalid type, only log files are supported.',
        'file-too-large': 'File too large.',
        'file-too-small': 'File too small.',
        'too-many-files': 'Too many files.',
      }[rejection.errors[0].code]!;

      messages.push(`Could not load algorithm from ${rejection.file.name}: ${errorType}`);
    }

    setError(new Error(messages.join('<br/>')));
  }, []);

  return (
    <HomeCard title="Load from file">
      <Text>
        Supports Prosperity server log files and JSON logs from the Rust backtester. Drop multiple files to merge
        multi-day runs into a single view. You can also drop <strong>metrics.json</strong> alongside submission logs.
      </Text>

      {error && <ErrorAlert error={error} />}
      {onDrop.error && <ErrorAlert error={onDrop.error} />}

      <Dropzone onDrop={onDrop.call} onReject={onReject} multiple={true} loading={onDrop.loading}>
        <Dropzone.Idle>
          <DropzoneContent />
        </Dropzone.Idle>
        <Dropzone.Accept>
          <DropzoneContent />
        </Dropzone.Accept>
      </Dropzone>
    </HomeCard>
  );
}
