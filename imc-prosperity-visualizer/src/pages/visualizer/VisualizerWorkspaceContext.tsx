import { createContext, ReactNode, useContext } from 'react';
import { Algorithm } from '../../models.ts';
import { ComparisonRun } from '../../store.ts';

interface VisualizerWorkspaceContextValue {
  workspaceId: string;
  label: string;
  algorithm: Algorithm | null;
  comparisonRuns: ComparisonRun[];
}

const VisualizerWorkspaceContext = createContext<VisualizerWorkspaceContextValue | null>(null);

export function VisualizerWorkspaceProvider({
  value,
  children,
}: {
  value: VisualizerWorkspaceContextValue;
  children: ReactNode;
}): ReactNode {
  return <VisualizerWorkspaceContext.Provider value={value}>{children}</VisualizerWorkspaceContext.Provider>;
}

export function useVisualizerWorkspace(): VisualizerWorkspaceContextValue {
  const value = useContext(VisualizerWorkspaceContext);
  if (value === null) {
    throw new Error('Visualizer workspace context is missing.');
  }
  return value;
}

export function useVisualizerWorkspaceAlgorithm(): Algorithm {
  const { algorithm } = useVisualizerWorkspace();
  if (algorithm === null) {
    throw new Error('This visualizer workspace does not have a loaded algorithm.');
  }
  return algorithm;
}

export function useVisualizerWorkspaceComparisonRuns(): ComparisonRun[] {
  return useVisualizerWorkspace().comparisonRuns;
}
