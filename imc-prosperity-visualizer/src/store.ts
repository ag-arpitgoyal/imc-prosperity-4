import { MantineColorScheme } from '@mantine/core';
import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { Algorithm, RunHistoryEntry } from './models.ts';

export interface ComparisonRun {
  name: string;
  algorithm: Algorithm;
}

export interface WorkspaceState {
  id: string;
  label: string;
  algorithm: Algorithm | null;
  comparisonRuns: ComparisonRun[];
}

export interface State {
  colorScheme: MantineColorScheme;

  idToken: string;
  round: string;

  workspaces: WorkspaceState[];
  activeWorkspaceId: string;
  pendingWorkspaceId: string | null;
  nextWorkspaceIndex: number;
  runHistory: RunHistoryEntry[];

  setColorScheme: (colorScheme: MantineColorScheme) => void;
  setIdToken: (idToken: string) => void;
  setRound: (round: string) => void;
  createWorkspace: (options?: { activate?: boolean; pending?: boolean; label?: string }) => string;
  activateWorkspace: (workspaceId: string) => void;
  markPendingWorkspace: (workspaceId: string | null) => void;
  renameWorkspace: (workspaceId: string, label: string) => void;
  closeWorkspace: (workspaceId: string) => void;
  setWorkspaceAlgorithm: (workspaceId: string, algorithm: Algorithm | null, suggestedLabel?: string) => void;
  addWorkspaceComparisonRun: (workspaceId: string, name: string, algorithm: Algorithm) => void;
  clearWorkspaceComparisonRuns: (workspaceId: string) => void;
  addRunHistory: (entry: RunHistoryEntry) => void;
  clearRunHistory: () => void;
}

const MAX_HISTORY = 20;

function createWorkspaceState(index: number, label?: string): WorkspaceState {
  return {
    id: `workspace-${index}`,
    label: label?.trim() || `Workspace ${index}`,
    algorithm: null,
    comparisonRuns: [],
  };
}

function isDefaultWorkspaceLabel(workspace: WorkspaceState): boolean {
  const match = workspace.id.match(/^workspace-(\d+)$/);
  if (match === null) {
    return false;
  }
  return workspace.label === `Workspace ${match[1]}`;
}

export const useStore = create<State>()(
  persist(
    (set, get) => ({
      colorScheme: 'auto',

      idToken: '',
      round: 'ROUND0',

      workspaces: [createWorkspaceState(1)],
      activeWorkspaceId: 'workspace-1',
      pendingWorkspaceId: null,
      nextWorkspaceIndex: 2,
      runHistory: [],

      setColorScheme: colorScheme => set({ colorScheme }),
      setIdToken: idToken => set({ idToken }),
      setRound: round => set({ round }),
      createWorkspace: options => {
        const nextIndex = get().nextWorkspaceIndex;
        const workspace = createWorkspaceState(nextIndex, options?.label);
        set(state => ({
          workspaces: [...state.workspaces, workspace],
          activeWorkspaceId: options?.activate ? workspace.id : state.activeWorkspaceId,
          pendingWorkspaceId: options?.pending ? workspace.id : state.pendingWorkspaceId,
          nextWorkspaceIndex: nextIndex + 1,
        }));
        return workspace.id;
      },
      activateWorkspace: workspaceId =>
        set(state => ({
          activeWorkspaceId: state.workspaces.some(workspace => workspace.id === workspaceId)
            ? workspaceId
            : state.activeWorkspaceId,
        })),
      markPendingWorkspace: workspaceId =>
        set(state => ({
          pendingWorkspaceId:
            workspaceId === null || state.workspaces.some(workspace => workspace.id === workspaceId)
              ? workspaceId
              : state.pendingWorkspaceId,
        })),
      renameWorkspace: (workspaceId, label) =>
        set(state => ({
          workspaces: state.workspaces.map(workspace =>
            workspace.id === workspaceId
              ? {
                  ...workspace,
                  label: label.trim() || workspace.label,
                }
              : workspace,
          ),
        })),
      closeWorkspace: workspaceId =>
        set(state => {
          if (state.workspaces.length <= 1) {
            return state;
          }
          const index = state.workspaces.findIndex(workspace => workspace.id === workspaceId);
          if (index === -1) {
            return state;
          }
          const nextWorkspaces = state.workspaces.filter(workspace => workspace.id !== workspaceId);
          const nextActiveWorkspaceId =
            state.activeWorkspaceId === workspaceId
              ? (nextWorkspaces[Math.max(0, index - 1)] ?? nextWorkspaces[0]).id
              : state.activeWorkspaceId;
          return {
            ...state,
            workspaces: nextWorkspaces,
            activeWorkspaceId: nextActiveWorkspaceId,
            pendingWorkspaceId: state.pendingWorkspaceId === workspaceId ? null : state.pendingWorkspaceId,
          };
        }),
      setWorkspaceAlgorithm: (workspaceId, algorithm, suggestedLabel) =>
        set(state => ({
          workspaces: state.workspaces.map(workspace => {
            if (workspace.id !== workspaceId) {
              return workspace;
            }
            const trimmedLabel = suggestedLabel?.trim() ?? '';
            const shouldRename =
              algorithm !== null && trimmedLabel.length > 0 && isDefaultWorkspaceLabel(workspace);
            return {
              ...workspace,
              algorithm,
              comparisonRuns: algorithm === null ? [] : workspace.comparisonRuns,
              label: shouldRename ? trimmedLabel : workspace.label,
            };
          }),
        })),
      addWorkspaceComparisonRun: (workspaceId, name, algorithm) =>
        set(state => ({
          workspaces: state.workspaces.map(workspace =>
            workspace.id === workspaceId
              ? {
                  ...workspace,
                  comparisonRuns: [...workspace.comparisonRuns, { name, algorithm }],
                }
              : workspace,
          ),
        })),
      clearWorkspaceComparisonRuns: workspaceId =>
        set(state => ({
          workspaces: state.workspaces.map(workspace =>
            workspace.id === workspaceId
              ? {
                  ...workspace,
                  comparisonRuns: [],
                }
              : workspace,
          ),
        })),
      addRunHistory: entry =>
        set({ runHistory: [entry, ...get().runHistory.filter(r => r.id !== entry.id)].slice(0, MAX_HISTORY) }),
      clearRunHistory: () => set({ runHistory: [] }),
    }),
    {
      name: 'imc-prosperity-visualizer',
      partialize: state => ({
        colorScheme: state.colorScheme,
        idToken: state.idToken,
        round: state.round,
        runHistory: state.runHistory,
      }),
    },
  ),
);
