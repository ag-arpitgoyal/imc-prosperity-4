import { Badge, Button, Group, Text, TextInput } from '@mantine/core';
import { Dropzone } from '@mantine/dropzone';
import { IconPlus, IconTrash, IconUpload } from '@tabler/icons-react';
import { ReactNode, useState } from 'react';
import { ErrorAlert } from '../../components/ErrorAlert.tsx';
import { useAsync } from '../../hooks/use-async.ts';
import { useStore } from '../../store.ts';
import { mergeAlgorithms, parseAlgorithmLogs } from '../../utils/algorithm.tsx';
import { HomeCard } from './HomeCard.tsx';

function readFileAsText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener('load', () => resolve(reader.result as string));
    reader.addEventListener('error', () => reject(new Error(`Failed to read ${file.name}`)));
    reader.readAsText(file);
  });
}

export function LoadComparison(): ReactNode {
  const activeWorkspace = useStore(state => state.workspaces.find(workspace => workspace.id === state.activeWorkspaceId) ?? null);
  const addWorkspaceComparisonRun = useStore(state => state.addWorkspaceComparisonRun);
  const clearWorkspaceComparisonRuns = useStore(state => state.clearWorkspaceComparisonRuns);

  const [error, setError] = useState<Error>();
  const [runName, setRunName] = useState('');
  const comparisonRuns = activeWorkspace?.comparisonRuns ?? [];

  const onDrop = useAsync(async (files: File[]) => {
    setError(undefined);

    const algorithms = await Promise.all(
      files.filter(f => !f.name.endsWith('metrics.json')).map(async file => {
        const text = await readFileAsText(file);
        return parseAlgorithmLogs(text);
      }),
    );

    const merged = mergeAlgorithms(algorithms);
    const name = runName.trim() || files.map(f => f.name).join(', ');
    if (activeWorkspace !== null) {
      addWorkspaceComparisonRun(activeWorkspace.id, name, merged);
    }
    setRunName('');
  });

  return (
    <HomeCard title="Multi-Run Comparison">
      <Text size="sm">
        Add multiple backtest runs to compare PnL side-by-side on the visualizer page. Load your primary run above first,
        then add comparison runs here.
      </Text>

      <Group gap="sm" mb="xs">
        <TextInput
          size="xs"
          placeholder="Run label (optional)"
          value={runName}
          onChange={e => setRunName(e.target.value)}
          style={{ flex: 1 }}
        />
        {comparisonRuns.length > 0 && (
          <Button
            variant="subtle"
            color="red"
            size="xs"
            leftSection={<IconTrash size={14} />}
            onClick={() => activeWorkspace && clearWorkspaceComparisonRuns(activeWorkspace.id)}
          >
            Clear all
          </Button>
        )}
      </Group>

      {comparisonRuns.length > 0 && (
        <Group gap="xs" mb="xs">
          {comparisonRuns.map((run, i) => (
            <Badge key={i} variant="light" size="sm">
              {run.name}
            </Badge>
          ))}
        </Group>
      )}

      {error && <ErrorAlert error={error} />}
      {onDrop.error && <ErrorAlert error={onDrop.error} />}

      <Dropzone onDrop={onDrop.call} multiple={true} loading={onDrop.loading}>
        <Dropzone.Idle>
          <Group justify="center" gap="xl" style={{ minHeight: 50, pointerEvents: 'none' }}>
            <IconPlus size={24} />
            <IconUpload size={24} />
            <Text size="sm" inline>
              Drop comparison run files
            </Text>
          </Group>
        </Dropzone.Idle>
        <Dropzone.Accept>
          <Group justify="center" gap="xl" style={{ minHeight: 50, pointerEvents: 'none' }}>
            <IconUpload size={24} />
            <Text size="sm" inline>
              Drop files
            </Text>
          </Group>
        </Dropzone.Accept>
      </Dropzone>
    </HomeCard>
  );
}
