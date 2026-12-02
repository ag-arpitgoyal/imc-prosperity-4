import { ActionIcon, Center, Container, Grid, Group, Loader, Stack, Tabs, Text, TextInput, Title } from '@mantine/core';
import { IconPencil, IconPlus, IconX } from '@tabler/icons-react';
import { KeyboardEvent, memo, MouseEvent, ReactNode, useCallback, useEffect, useMemo, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useStore, type WorkspaceState } from '../../store.ts';
import { formatNumber } from '../../utils/format.ts';
import { AlgorithmSummaryCard } from './AlgorithmSummaryCard.tsx';
import { CollapsibleGridSection } from './CollapsibleGridSection.tsx';
import { ComparisonChart } from './ComparisonChart.tsx';
import { ConversionPriceChart } from './ConversionPriceChart.tsx';
import { DrawdownChart } from './DrawdownChart.tsx';
import { EnvironmentChart } from './EnvironmentChart.tsx';
import { ExportButtons } from './ExportButtons.tsx';
import { MetricsCard } from './MetricsCard.tsx';
import { OrderBookDepthChart } from './OrderBookDepthChart.tsx';
import { PlainValueObservationChart } from './PlainValueObservationChart.tsx';
import { PositionChart } from './PositionChart.tsx';
import { ProductPriceChart } from './ProductPriceChart.tsx';
import { ProfitLossChart } from './ProfitLossChart.tsx';
import { SpreadChart } from './SpreadChart.tsx';
import { StrategyLogCard } from './StrategyLogCard.tsx';
import { TimestampsCard } from './TimestampsCard.tsx';
import { TradeHistoryCard } from './TradeHistoryCard.tsx';
import { TransportChart } from './TransportChart.tsx';
import { VisualizerCard } from './VisualizerCard.tsx';
import { VisualizerRouteVisibilityProvider } from './VisualizerRouteVisibilityContext.tsx';
import { VisualizerWorkspaceProvider } from './VisualizerWorkspaceContext.tsx';
import { VolumeChart } from './VolumeChart.tsx';
import { ZoomLinkProvider } from './zoom-link/ZoomLinkContext.tsx';

const WORKSPACE_CACHE_TTL_MS = 2 * 60 * 1000;
const WORKSPACE_CACHE_SWEEP_MS = 15 * 1000;

function EmptyWorkspaceState({ workspaceLabel }: { workspaceLabel: string }): ReactNode {
  return (
    <Grid>
      <Grid.Col span={12}>
        <VisualizerCard>
          <Center py="xl">
            <Stack gap="xs" align="center">
              <Title order={4}>{workspaceLabel} is ready for a run</Title>
              <Text c="dimmed" ta="center">
                Go to Home and upload logs for this workspace. Once a run is loaded, this tab will render its own
                independent dashboard.
              </Text>
            </Stack>
          </Center>
        </VisualizerCard>
      </Grid.Col>
    </Grid>
  );
}

function WorkspaceLoadingState({ workspaceLabel }: { workspaceLabel: string }): ReactNode {
  return (
    <Grid>
      <Grid.Col span={12}>
        <VisualizerCard>
          <Center py="xl">
            <Stack gap="xs" align="center">
              <Loader size="sm" />
              <Title order={4}>Loading {workspaceLabel}</Title>
              <Text c="dimmed" ta="center">
                Preparing this workspace so you can switch back and forth without a full remount next time.
              </Text>
            </Stack>
          </Center>
        </VisualizerCard>
      </Grid.Col>
    </Grid>
  );
}

function VisualizerWorkspace({ workspace }: { workspace: WorkspaceState }): ReactNode {
  const { id: workspaceId, label, algorithm, comparisonRuns } = workspace;

  if (algorithm === null) {
    return (
      <VisualizerWorkspaceProvider value={{ workspaceId, label, algorithm: null, comparisonRuns }}>
        <EmptyWorkspaceState workspaceLabel={label} />
      </VisualizerWorkspaceProvider>
    );
  }

  const hasData = algorithm.data.length > 0;
  const hasTradeHistory = algorithm.tradeHistory && algorithm.tradeHistory.length > 0;
  const hasComparison = comparisonRuns.length > 0;
  const hasLambdaLogs = algorithm.lambdaLogTexts && algorithm.lambdaLogTexts.length > 0;

  const conversionProducts = useMemo(() => {
    const products = new Set<string>();
    for (const row of algorithm.data) {
      for (const product of Object.keys(row.state.observations.conversionObservations)) {
        products.add(product);
      }
    }
    return products;
  }, [algorithm]);

  const profitLoss = useMemo(() => {
    let total = 0;
    if (algorithm.activityLogs.length > 0) {
      const lastTimestamp = algorithm.activityLogs[algorithm.activityLogs.length - 1].timestamp;
      for (let i = algorithm.activityLogs.length - 1; i >= 0 && algorithm.activityLogs[i].timestamp == lastTimestamp; i--) {
        total += algorithm.activityLogs[i].profitLoss;
      }
    }
    return total;
  }, [algorithm]);

  const { sortedSymbols, sortedPlainValueObservationSymbols } = useMemo(() => {
    const symbols = new Set<string>();
    const plainValueObservationSymbols = new Set<string>();

    if (hasData) {
      for (let i = 0; i < algorithm.data.length; i += 1000) {
        const row = algorithm.data[i];

        for (const key of Object.keys(row.state.listings)) {
          symbols.add(key);
        }

        for (const key of Object.keys(row.state.observations.plainValueObservations)) {
          plainValueObservationSymbols.add(key);
        }
      }
    } else {
      for (const row of algorithm.activityLogs) {
        symbols.add(row.product);
      }
    }

    return {
      sortedSymbols: [...symbols].sort((a, b) => a.localeCompare(b)),
      sortedPlainValueObservationSymbols: [...plainValueObservationSymbols].sort((a, b) => a.localeCompare(b)),
    };
  }, [algorithm, hasData]);

  const scopedSectionId = useCallback((suffix: string): string => `${workspaceId}:${suffix}`, [workspaceId]);
  const sectionKey = useCallback(
    (symbol: string, suffix: string): string => scopedSectionId(`symbol-${symbol.replace(/[^a-zA-Z0-9_-]/g, '_')}-${suffix}`),
    [scopedSectionId],
  );

  const symbolColumns = useMemo((): ReactNode[] => {
    const columns: ReactNode[] = [];
    sortedSymbols.forEach(symbol => {
      columns.push(
        <Grid.Col key={`${symbol} - product price`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'price')} title={`${symbol} — price`}>
            <ProductPriceChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );

      columns.push(
        <Grid.Col key={`${symbol} - volume`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'volume')} title={`${symbol} — volume`}>
            <VolumeChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );

      columns.push(
        <Grid.Col key={`${symbol} - spread`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'spread')} title={`${symbol} — spread`}>
            <SpreadChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );

      columns.push(
        <Grid.Col key={`${symbol} - depth`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'depth')} title={`${symbol} — depth`}>
            <OrderBookDepthChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );

      if (!hasData || !conversionProducts.has(symbol)) {
        return;
      }

      columns.push(
        <Grid.Col key={`${symbol} - conversion price`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'conversion')} title={`${symbol} — conversion`}>
            <ConversionPriceChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );

      columns.push(
        <Grid.Col key={`${symbol} - transport`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'transport')} title={`${symbol} — transport`}>
            <TransportChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );

      columns.push(
        <Grid.Col key={`${symbol} - environment`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'environment')} title={`${symbol} — environment`}>
            <EnvironmentChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );

      columns.push(<Grid.Col key={`${symbol} - environment spacer`} span={{ xs: 12, sm: 6 }} />);
    });

    sortedPlainValueObservationSymbols.forEach(symbol => {
      columns.push(
        <Grid.Col key={`${symbol} - plain value observation`} span={{ xs: 12, sm: 6 }}>
          <CollapsibleGridSection sectionId={sectionKey(symbol, 'plain-value')} title={`${symbol} — plain value`}>
            <PlainValueObservationChart symbol={symbol} />
          </CollapsibleGridSection>
        </Grid.Col>,
      );
    });

    return columns;
  }, [conversionProducts, hasData, sectionKey, sortedPlainValueObservationSymbols, sortedSymbols]);

  return (
    <VisualizerWorkspaceProvider value={{ workspaceId, label, algorithm, comparisonRuns }}>
      <ZoomLinkProvider>
        <Grid>
          {/* Metrics summary card at the top */}
          {algorithm.metrics && (
            <Grid.Col span={12}>
              <CollapsibleGridSection sectionId={scopedSectionId('metrics')} title="Backtest metrics">
                <MetricsCard metrics={algorithm.metrics} />
              </CollapsibleGridSection>
            </Grid.Col>
          )}

          <Grid.Col span={12}>
            <CollapsibleGridSection sectionId={scopedSectionId('final-pnl-banner')} title="Final P/L">
              <VisualizerCard>
                <Center>
                  <Title order={2}>Final Profit / Loss: {formatNumber(profitLoss)}</Title>
                </Center>
              </VisualizerCard>
            </CollapsibleGridSection>
          </Grid.Col>

          <Grid.Col span={{ xs: 12, sm: 6 }}>
            <CollapsibleGridSection sectionId={scopedSectionId('chart-pnl')} title="PnL chart">
              <ProfitLossChart symbols={sortedSymbols} />
            </CollapsibleGridSection>
          </Grid.Col>
          <Grid.Col span={{ xs: 12, sm: 6 }}>
            <CollapsibleGridSection sectionId={scopedSectionId('chart-drawdown')} title="Drawdown chart">
              <DrawdownChart symbols={sortedSymbols} />
            </CollapsibleGridSection>
          </Grid.Col>

          {hasData && (
            <Grid.Col span={{ xs: 12, sm: hasComparison ? 6 : 12 }}>
              <CollapsibleGridSection sectionId={scopedSectionId('chart-positions')} title="Positions">
                <PositionChart symbols={sortedSymbols} />
              </CollapsibleGridSection>
            </Grid.Col>
          )}

          {hasComparison && (
            <Grid.Col span={{ xs: 12, sm: hasData ? 6 : 12 }}>
              <CollapsibleGridSection sectionId={scopedSectionId('chart-comparison')} title="PnL comparison">
                <ComparisonChart />
              </CollapsibleGridSection>
            </Grid.Col>
          )}

          {/* Per-symbol charts */}
          {symbolColumns}

          {/* Trade history card */}
          {hasTradeHistory && (
            <Grid.Col span={12}>
              <CollapsibleGridSection sectionId={scopedSectionId('trade-history')} title="Trade history">
                <TradeHistoryCard />
              </CollapsibleGridSection>
            </Grid.Col>
          )}

          {hasLambdaLogs && (
            <Grid.Col span={12}>
              <CollapsibleGridSection sectionId={scopedSectionId('strategy-log')} title="Strategy debug log">
                <StrategyLogCard />
              </CollapsibleGridSection>
            </Grid.Col>
          )}

          {hasData && (
            <Grid.Col span={12}>
              <CollapsibleGridSection sectionId={scopedSectionId('timestamps')} title="Timestamps">
                <TimestampsCard />
              </CollapsibleGridSection>
            </Grid.Col>
          )}

          <Grid.Col span={12}>
            <CollapsibleGridSection sectionId={scopedSectionId('export')} title="Export">
              <ExportButtons />
            </CollapsibleGridSection>
          </Grid.Col>

          {algorithm.summary && (
            <Grid.Col span={12}>
              <CollapsibleGridSection sectionId={scopedSectionId('algorithm-summary')} title="Algorithm summary">
                <AlgorithmSummaryCard />
              </CollapsibleGridSection>
            </Grid.Col>
          )}
        </Grid>
      </ZoomLinkProvider>
    </VisualizerWorkspaceProvider>
  );
}

const MemoizedVisualizerWorkspace = memo(
  VisualizerWorkspace,
  (previousProps, nextProps) => previousProps.workspace === nextProps.workspace,
);

export function VisualizerPage({
  isRouteVisible = true,
  activationToken = 0,
}: {
  isRouteVisible?: boolean;
  activationToken?: number;
}): ReactNode {
  const workspaces = useStore(state => state.workspaces);
  const activeWorkspaceId = useStore(state => state.activeWorkspaceId);
  const pendingWorkspaceId = useStore(state => state.pendingWorkspaceId);
  const createWorkspace = useStore(state => state.createWorkspace);
  const activateWorkspace = useStore(state => state.activateWorkspace);
  const renameWorkspace = useStore(state => state.renameWorkspace);
  const closeWorkspaceInStore = useStore(state => state.closeWorkspace);
  const { search } = useLocation();
  const navigate = useNavigate();
  const [editingWorkspaceId, setEditingWorkspaceId] = useState<string | null>(null);
  const [editingLabel, setEditingLabel] = useState('');
  const [cachedWorkspaceExpiries, setCachedWorkspaceExpiries] = useState<Record<string, number>>(() => ({
    [activeWorkspaceId]: Number.POSITIVE_INFINITY,
  }));
  const [loadingWorkspaceId, setLoadingWorkspaceId] = useState<string | null>(null);
  const [workspaceActivationToken, setWorkspaceActivationToken] = useState(0);

  const addWorkspace = useCallback((): void => {
    createWorkspace({ activate: true, pending: true });
    navigate(`/${search}`);
  }, [createWorkspace, navigate, search]);

  const handleWorkspaceChange = useCallback(
    (workspaceId: string): void => {
      if (workspaceId === activeWorkspaceId) {
        return;
      }
      const now = Date.now();
      const isCached = (cachedWorkspaceExpiries[workspaceId] ?? 0) > now;
      if (!isCached) {
        setLoadingWorkspaceId(workspaceId);
      }
      activateWorkspace(workspaceId);
    },
    [activateWorkspace, activeWorkspaceId, cachedWorkspaceExpiries],
  );

  const startRenaming = useCallback((workspace: WorkspaceState): void => {
    setEditingWorkspaceId(workspace.id);
    setEditingLabel(workspace.label);
  }, []);

  const stopRenaming = useCallback((): void => {
    setEditingWorkspaceId(null);
    setEditingLabel('');
  }, []);

  const commitRename = useCallback((): void => {
    if (editingWorkspaceId !== null) {
      renameWorkspace(editingWorkspaceId, editingLabel);
    }
    stopRenaming();
  }, [editingLabel, editingWorkspaceId, renameWorkspace, stopRenaming]);

  const handleRenameKeyDown = useCallback(
    (event: KeyboardEvent<HTMLInputElement>): void => {
      if (event.key === 'Enter') {
        event.preventDefault();
        commitRename();
      } else if (event.key === 'Escape') {
        event.preventDefault();
        stopRenaming();
      }
    },
    [commitRename, stopRenaming],
  );

  const handleCloseWorkspace = useCallback(
    (workspaceId: string): void => {
      if (editingWorkspaceId === workspaceId) {
        stopRenaming();
      }
      setCachedWorkspaceExpiries(current => {
        const next = { ...current };
        delete next[workspaceId];
        return next;
      });
      setLoadingWorkspaceId(current => (current === workspaceId ? null : current));
      closeWorkspaceInStore(workspaceId);
    },
    [closeWorkspaceInStore, editingWorkspaceId, stopRenaming],
  );

  const visualizerAccessible = workspaces.some(workspace => workspace.algorithm !== null) || pendingWorkspaceId !== null;
  const activeWorkspace = useMemo(
    () => workspaces.find(workspace => workspace.id === activeWorkspaceId) ?? workspaces[0] ?? null,
    [activeWorkspaceId, workspaces],
  );
  const cachedWorkspaceIdSet = useMemo(() => {
    const now = Date.now();
    const ids = new Set<string>();
    for (const [workspaceId, expiry] of Object.entries(cachedWorkspaceExpiries)) {
      if (expiry > now) {
        ids.add(workspaceId);
      }
    }
    ids.add(activeWorkspaceId);
    return ids;
  }, [activeWorkspaceId, cachedWorkspaceExpiries]);

  useEffect(() => {
    const existingIds = new Set(workspaces.map(workspace => workspace.id));
    const now = Date.now();
    setCachedWorkspaceExpiries(current => {
      const next: Record<string, number> = {};
      for (const [workspaceId, expiry] of Object.entries(current)) {
        if (existingIds.has(workspaceId) && expiry > now) {
          next[workspaceId] = expiry;
        }
      }
      if (loadingWorkspaceId !== activeWorkspaceId) {
        next[activeWorkspaceId] = Number.POSITIVE_INFINITY;
      }
      return next;
    });
  }, [activeWorkspaceId, loadingWorkspaceId, workspaces]);

  useEffect(() => {
    if (loadingWorkspaceId === null || loadingWorkspaceId !== activeWorkspaceId) {
      return;
    }
    const frameId = requestAnimationFrame(() => {
      const expiry = Date.now() + WORKSPACE_CACHE_TTL_MS;
      setCachedWorkspaceExpiries(current => ({
        ...current,
        [loadingWorkspaceId]: Number.POSITIVE_INFINITY,
      }));
      setLoadingWorkspaceId(current => (current === loadingWorkspaceId ? null : current));
      requestAnimationFrame(() => {
        setCachedWorkspaceExpiries(current => ({
          ...current,
          [loadingWorkspaceId]: expiry,
          [activeWorkspaceId]: expiry,
        }));
      });
    });
    return () => {
      cancelAnimationFrame(frameId);
    };
  }, [activeWorkspaceId, loadingWorkspaceId]);

  useEffect(() => {
    if (loadingWorkspaceId === activeWorkspaceId) {
      return;
    }
    const now = Date.now();
    setCachedWorkspaceExpiries(current => ({
      ...current,
      [activeWorkspaceId]: now + WORKSPACE_CACHE_TTL_MS,
    }));
  }, [activeWorkspaceId, loadingWorkspaceId]);

  useEffect(() => {
    const intervalId = window.setInterval(() => {
      const now = Date.now();
      setCachedWorkspaceExpiries(current => {
        let changed = false;
        const next: Record<string, number> = {};
        for (const [workspaceId, expiry] of Object.entries(current)) {
          if (workspaceId === activeWorkspaceId || expiry > now) {
            next[workspaceId] = workspaceId === activeWorkspaceId ? now + WORKSPACE_CACHE_TTL_MS : expiry;
          } else {
            changed = true;
          }
        }
        return changed ? next : current;
      });
    }, WORKSPACE_CACHE_SWEEP_MS);
    return () => {
      window.clearInterval(intervalId);
    };
  }, [activeWorkspaceId]);

  useEffect(() => {
    if (!isRouteVisible) {
      return;
    }
    setWorkspaceActivationToken(current => current + 1);
  }, [activeWorkspaceId, isRouteVisible]);

  if (!visualizerAccessible || activeWorkspace === null) {
    return <Navigate to={`/${search}`} />;
  }

  return (
    <Container fluid>
      <Tabs value={activeWorkspace.id} onChange={value => value && handleWorkspaceChange(value)} keepMounted>
          <Group justify="space-between" align="center" wrap="nowrap" mb="md" gap="sm">
            <Tabs.List style={{ flex: 1, minWidth: 0 }}>
              {workspaces.map(workspace => (
                <Tabs.Tab key={workspace.id} value={workspace.id}>
                  <Group gap={6} wrap="nowrap">
                    {editingWorkspaceId === workspace.id ? (
                      <TextInput
                        value={editingLabel}
                        size="xs"
                        aria-label={`Rename ${workspace.label}`}
                        onChange={event => setEditingLabel(event.currentTarget.value)}
                        onBlur={commitRename}
                        onKeyDown={handleRenameKeyDown}
                        onClick={(event: MouseEvent<HTMLInputElement>) => {
                          event.preventDefault();
                          event.stopPropagation();
                        }}
                        onMouseDown={(event: MouseEvent<HTMLInputElement>) => {
                          event.preventDefault();
                          event.stopPropagation();
                        }}
                        autoFocus
                        style={{ minWidth: 120 }}
                      />
                    ) : (
                      <Text
                        size="sm"
                        onDoubleClick={(event: MouseEvent<HTMLDivElement>) => {
                          event.preventDefault();
                          event.stopPropagation();
                          startRenaming(workspace);
                        }}
                      >
                        {workspace.label}
                      </Text>
                    )}
                    <ActionIcon
                      component="span"
                      size="xs"
                      variant="subtle"
                      color="gray"
                      aria-label={`Rename ${workspace.label}`}
                      onClick={(event: MouseEvent<HTMLSpanElement>) => {
                        event.preventDefault();
                        event.stopPropagation();
                        startRenaming(workspace);
                      }}
                    >
                      <IconPencil size={12} />
                    </ActionIcon>
                    {workspaces.length > 1 && (
                      <ActionIcon
                        component="span"
                        size="xs"
                        variant="subtle"
                        color="gray"
                        aria-label={`Close ${workspace.label}`}
                        onClick={(event: MouseEvent<HTMLSpanElement>) => {
                          event.preventDefault();
                          event.stopPropagation();
                          handleCloseWorkspace(workspace.id);
                        }}
                      >
                        <IconX size={12} />
                      </ActionIcon>
                    )}
                  </Group>
                </Tabs.Tab>
              ))}
            </Tabs.List>
            <ActionIcon variant="light" color="blue" onClick={addWorkspace} aria-label="Add workspace tab">
              <IconPlus size={16} />
            </ActionIcon>
          </Group>

        {workspaces.map(workspace => {
          const isWarm = cachedWorkspaceIdSet.has(workspace.id);
          const isActiveWorkspace = workspace.id === activeWorkspace.id;
          const isColdActive = isActiveWorkspace && loadingWorkspaceId === workspace.id && !isWarm;
          return (
            <Tabs.Panel key={workspace.id} value={workspace.id} pt={0}>
              <VisualizerRouteVisibilityProvider
                value={{
                  isRouteVisible: isRouteVisible && isActiveWorkspace,
                  activationToken: isActiveWorkspace ? activationToken + workspaceActivationToken : activationToken,
                }}
              >
                {isColdActive ? (
                  <WorkspaceLoadingState workspaceLabel={workspace.label} />
                ) : isWarm ? (
                  <MemoizedVisualizerWorkspace workspace={workspace} />
                ) : null}
              </VisualizerRouteVisibilityProvider>
            </Tabs.Panel>
          );
        })}
      </Tabs>
    </Container>
  );
}
