import { Badge, Grid, Group, Table, Text, Title } from '@mantine/core';
import { ReactNode } from 'react';
import { BacktestMetrics } from '../../models.ts';
import { formatNumber } from '../../utils/format.ts';
import { VisualizerCard } from './VisualizerCard.tsx';

export interface MetricsCardProps {
  metrics: BacktestMetrics;
}

export function MetricsCard({ metrics }: MetricsCardProps): ReactNode {
  return (
    <VisualizerCard title="Backtest Summary">
      <Grid>
        <Grid.Col span={{ xs: 12, sm: 6 }}>
          <Group gap="xs" mb="xs">
            <Badge color="blue" variant="light">
              {metrics.runId}
            </Badge>
            <Badge color="gray" variant="light">
              Day {metrics.day}
            </Badge>
            <Badge color="teal" variant="light">
              {formatNumber(metrics.tickCount)} ticks
            </Badge>
            <Badge color="violet" variant="light">
              {formatNumber(metrics.ownTradeCount)} trades
            </Badge>
          </Group>

          <Table withColumnBorders horizontalSpacing={8} verticalSpacing={4}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Product</Table.Th>
                <Table.Th>PnL</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {Object.entries(metrics.finalPnlByProduct)
                .sort(([a], [b]) => a.localeCompare(b))
                .map(([product, pnl]) => (
                  <Table.Tr key={product}>
                    <Table.Td>{product}</Table.Td>
                    <Table.Td style={{ color: pnl >= 0 ? '#27ae60' : '#c0392b' }}>
                      {formatNumber(pnl)}
                    </Table.Td>
                  </Table.Tr>
                ))}
              <Table.Tr style={{ fontWeight: 'bold' }}>
                <Table.Td>Total</Table.Td>
                <Table.Td style={{ color: metrics.finalPnlTotal >= 0 ? '#27ae60' : '#c0392b' }}>
                  {formatNumber(metrics.finalPnlTotal)}
                </Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
        </Grid.Col>

        <Grid.Col span={{ xs: 12, sm: 6 }}>
          <Title order={5} mb="xs">
            Matching Parameters
          </Title>
          <Table withColumnBorders horizontalSpacing={8} verticalSpacing={4}>
            <Table.Tbody>
              <Table.Tr>
                <Table.Td>Trade Match Mode</Table.Td>
                <Table.Td>
                  <Badge variant="light">{metrics.matching.tradeMatchMode}</Badge>
                </Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Td>Price Slippage (bps)</Table.Td>
                <Table.Td>{metrics.matching.priceSlippageBps}</Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Td>Queue Penetration</Table.Td>
                <Table.Td>{(metrics.matching.queuePenetration * 100).toFixed(0)}%</Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Td>Trader</Table.Td>
                <Table.Td>{metrics.traderPath}</Table.Td>
              </Table.Tr>
              <Table.Tr>
                <Table.Td>Generated</Table.Td>
                <Table.Td>
                  <Text size="sm">{new Date(metrics.generatedAt).toLocaleString()}</Text>
                </Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
        </Grid.Col>
      </Grid>
    </VisualizerCard>
  );
}
