import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { IconArrowBack } from '@tabler/icons-react'
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ApiError } from '../../api/client'
import { errorMessage } from '../../api/errors'
import { type ItemWithStock, getItem } from '../../api/items'
import { type Movement, listMovements } from '../../api/stock'
import { useCan } from '../../auth/useMe'
import { Ltr } from '../../components/Ltr'

import { formatCost, formatDate, formatMoney, formatQuantity } from '../../format'
import { type MovementKind, StockMovementModal } from './StockMovementModal'

export function ItemPage() {
  const { t, i18n } = useTranslation()
  const can = useCan()
  const itemId = Number(useParams().itemId)
  const [recording, setRecording] = useState<MovementKind | null>(null)

  // Both keys start with 'items', so saving anything about items refreshes them.
  const item = useQuery({ queryKey: ['items', itemId], queryFn: () => getItem(itemId) })
  const movements = useInfiniteQuery({
    queryKey: ['items', itemId, 'movements'],
    queryFn: ({ pageParam }) => listMovements(itemId, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (lastPage) => lastPage.next_before_id ?? undefined,
  })

  const back = (
    <Anchor component={Link} to="/items" size="sm">
      <Group gap={4}>
        <IconArrowBack size={14} />
        {t('nav.items')}
      </Group>
    </Anchor>
  )

  if (item.isPending) return <Loader />
  if (item.isError) {
    const missing = item.error instanceof ApiError && item.error.code === 'item_not_found'
    return (
      <Stack>
        {back}
        <Alert color="red" title={missing ? t('item.notFound') : errorMessage(t, item.error)} />
      </Stack>
    )
  }

  const data = item.data
  const arabic = i18n.language === 'ar'
  const rows = movements.data?.pages.flatMap((page) => page.items) ?? []
  const hasNoMovements = movements.isSuccess && rows.length === 0

  return (
    <Stack>
      {back}

      <Group justify="space-between" align="flex-start">
        <div>
          <Group gap="xs">
            <Title order={2}>
              {data.code} · {arabic ? data.name_ar : data.name_en}
            </Title>
            {data.is_low_stock && (
              <Badge color="red" variant="filled">
                {t('items.lowStock')}
              </Badge>
            )}
            {!data.is_active && <Badge color="gray">{t('common.inactive')}</Badge>}
          </Group>
          <Text c="dimmed">{arabic ? data.name_en : data.name_ar}</Text>
        </div>

        <Group>
          {hasNoMovements && can('stock.receive') && (
            <Button variant="light" disabled={!data.is_active} onClick={() => setRecording('opening')}>
              {t('item.actions.opening')}
            </Button>
          )}
          {can('stock.receive') && (
            <Button disabled={!data.is_active} onClick={() => setRecording('receipt')}>
              {t('item.actions.receive')}
            </Button>
          )}
          {can('stock.adjust') && (
            <Button
              variant="default"
              disabled={!data.is_active}
              onClick={() => setRecording('adjustment')}
            >
              {t('item.actions.adjust')}
            </Button>
          )}
        </Group>
      </Group>

      {!data.is_active && <Alert color="gray">{t('item.inactiveNote')}</Alert>}

      <StockStats item={data} />

      <Title order={3}>{t('item.history')}</Title>
      {movements.isPending ? (
        <Loader />
      ) : movements.isError ? (
        <Alert color="red" title={errorMessage(t, movements.error)} />
      ) : rows.length === 0 ? (
        <Text c="dimmed">{t('item.noMovements')}</Text>
      ) : (
        <>
          <MovementsTable movements={rows} unit={data.unit.code} />
          {movements.hasNextPage && (
            <Button
              variant="default"
              onClick={() => void movements.fetchNextPage()}
              loading={movements.isFetchingNextPage}
              style={{ alignSelf: 'center' }}
            >
              {t('common.loadMore')}
            </Button>
          )}
        </>
      )}

      {recording && (
        <StockMovementModal item={data} kind={recording} onClose={() => setRecording(null)} />
      )}
    </Stack>
  )
}

function StockStats({ item }: { item: ItemWithStock }) {
  const { t } = useTranslation()
  const stats = [
    { label: t('item.stats.stock'), value: `${formatQuantity(item.stock_quantity)} ${item.unit.code}` },
    { label: t('item.stats.averageCost'), value: `${formatCost(item.average_cost)} ${t('item.sar')}` },
    { label: t('item.stats.value'), value: `${formatMoney(item.stock_value)} ${t('item.sar')}` },
    { label: t('item.stats.minimum'), value: `${formatQuantity(item.min_stock_level)} ${item.unit.code}` },
  ]
  return (
    <SimpleGrid cols={{ base: 2, sm: 4 }}>
      {stats.map((stat) => (
        <Card key={stat.label} withBorder padding="sm">
          <Text size="xs" c="dimmed">
            {stat.label}
          </Text>
          <Text fw={600} size="lg">
            {stat.value}
          </Text>
        </Card>
      ))}
    </SimpleGrid>
  )
}

function MovementsTable({ movements, unit }: { movements: Movement[]; unit: string }) {
  const { t, i18n } = useTranslation()
  return (
    <Table.ScrollContainer minWidth={820}>
      <Table striped>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('item.columns.date')}</Table.Th>
            <Table.Th>{t('item.columns.type')}</Table.Th>
            <Table.Th ta="end">{t('item.columns.quantity')}</Table.Th>
            <Table.Th ta="end">{t('item.columns.unitCost')}</Table.Th>
            <Table.Th ta="end">{t('item.columns.value')}</Table.Th>
            <Table.Th ta="end">{t('item.columns.balance')}</Table.Th>
            <Table.Th ta="end">{t('item.columns.averageAfter')}</Table.Th>
            <Table.Th>{t('item.columns.note')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {movements.map((movement) => {
            const incoming = !movement.quantity.startsWith('-')
            return (
              <Table.Tr key={movement.id}>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>
                  {formatDate(movement.occurred_on, i18n.language)}
                </Table.Td>
                <Table.Td>{t(`item.types.${movement.entry_type}`)}</Table.Td>
                {/* Ltr keeps the sign on the left of the number in Arabic too */}
                <Table.Td ta="end" c={incoming ? 'green.8' : 'red.8'}>
                  <Ltr>
                    {incoming ? '+' : ''}
                    {formatQuantity(movement.quantity)}
                  </Ltr>
                </Table.Td>
                <Table.Td ta="end">{formatCost(movement.unit_cost)}</Table.Td>
                <Table.Td ta="end">
                  <Ltr>{formatMoney(movement.value)}</Ltr>
                </Table.Td>
                <Table.Td ta="end" fw={500}>
                  {formatQuantity(movement.balance_quantity)} {unit}
                </Table.Td>
                <Table.Td ta="end">{formatCost(movement.balance_average_cost)}</Table.Td>
                <Table.Td>
                  <Text size="sm" c="dimmed" lineClamp={2}>
                    {movement.note}
                  </Text>
                </Table.Td>
              </Table.Tr>
            )
          })}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
  )
}
