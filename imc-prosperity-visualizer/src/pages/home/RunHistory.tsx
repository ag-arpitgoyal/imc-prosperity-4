import { Badge, Button, Group, Table, Text, Tooltip } from '@mantine/core';
import { IconTrash } from '@tabler/icons-react';
import { ReactNode } from 'react';
import { useStore } from '../../store.ts';
import { formatNumber } from '../../utils/format.ts';
import { HomeCard } from './HomeCard.tsx';

export function RunHistory(): ReactNode {
  const runHistory = useStore(state => state.runHistory);
  const clearRunHistory = useStore(state => state.clearRunHistory);

  if (runHistory.length === 0) return null;

  return (
    <HomeCard title="Run History">
      <Text size="sm">Previous runs loaded in this browser (stored locally, last 20).</Text>

      <Table.ScrollContainer minWidth={500}>
        <Table withColumnBorders horizontalSpacing={8} verticalSpacing={4} striped>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>File</Table.Th>
              <Table.Th>Loaded</Table.Th>
              <Table.Th>Final PnL</Table.Th>
              <Table.Th>Products</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {runHistory.map(entry => (
              <Table.Tr key={entry.id}>
                <Table.Td>
                  <Text size="sm" lineClamp={1}>
                    {entry.filename}
                  </Text>
                </Table.Td>
                <Table.Td>
                  <Text size="sm">{new Date(entry.loadedAt).toLocaleString()}</Text>
                </Table.Td>
                <Table.Td>
                  <Text size="sm" c={entry.finalPnl >= 0 ? 'green' : 'red'} fw="bold">
                    {formatNumber(entry.finalPnl)}
                  </Text>
                </Table.Td>
                <Table.Td>
                  <Group gap={4}>
                    {Object.entries(entry.pnlByProduct).map(([product, pnl]) => (
                      <Tooltip key={product} label={`${product}: ${formatNumber(pnl)}`}>
                        <Badge size="sm" color={pnl >= 0 ? 'green' : 'red'} variant="light">
                          {product.substring(0, 3)}
                        </Badge>
                      </Tooltip>
                    ))}
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>

      <Group justify="flex-end">
        <Button
          variant="subtle"
          color="red"
          size="xs"
          leftSection={<IconTrash size={14} />}
          onClick={clearRunHistory}
        >
          Clear history
        </Button>
      </Group>
    </HomeCard>
  );
}
