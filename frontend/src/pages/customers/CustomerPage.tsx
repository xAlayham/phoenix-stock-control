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
  Text,
  Title,
} from '@mantine/core'
import { IconArrowBack, IconPlus } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ApiError } from '../../api/client'
import { type Customer, getCustomer, getCustomerTotals } from '../../api/customers'
import { errorMessage } from '../../api/errors'
import { useCan } from '../../auth/useMe'
import { Ltr } from '../../components/Ltr'

import { formatDate, formatMoney } from '../../format'
import { NotesTable } from '../deliveryNotes/NotesTable'
import { useDeliveryNoteList } from '../deliveryNotes/useDeliveryNoteList'
import { CustomerFormModal } from './CustomerFormModal'

export function CustomerPage() {
  const { t } = useTranslation()
  const can = useCan()
  const customerId = Number(useParams().customerId)
  const [editing, setEditing] = useState(false)

  // Under 'customers', so saving the customer refreshes it.
  const customer = useQuery({ queryKey: ['customers', customerId], queryFn: () => getCustomer(customerId) })

  const back = (
    <Anchor component={Link} to="/customers" size="sm">
      <Group gap={4}>
        <IconArrowBack size={14} />
        {t('nav.customers')}
      </Group>
    </Anchor>
  )

  if (customer.isPending) return <Loader />
  if (customer.isError) {
    const missing = customer.error instanceof ApiError && customer.error.code === 'customer_not_found'
    return (
      <Stack>
        {back}
        <Alert color="red" title={missing ? t('customer.notFound') : errorMessage(t, customer.error)} />
      </Stack>
    )
  }

  const data = customer.data
  return (
    <Stack>
      {back}

      <Group justify="space-between" align="flex-start">
        <Group gap="xs">
          <Title order={2}>
            {data.code} · <bdi>{data.name}</bdi>
          </Title>
          {!data.is_active && <Badge color="gray">{t('common.inactive')}</Badge>}
        </Group>
        <Group>
          {can('customers.manage') && (
            <Button variant="default" onClick={() => setEditing(true)}>
              {t('common.edit')}
            </Button>
          )}
          {data.is_active && can('delivery_notes.edit') && (
            <Button
              component={Link}
              to={`/delivery-notes/new?customer=${data.id}`}
              leftSection={<IconPlus size={16} />}
            >
              {t('deliveryNotes.new')}
            </Button>
          )}
        </Group>
      </Group>

      <Details customer={data} />
      <Totals customerId={data.id} />

      <Title order={3}>{t('customer.history')}</Title>
      <History customerId={data.id} />

      {editing && <CustomerFormModal customer={data} onClose={() => setEditing(false)} />}
    </Stack>
  )
}

function Details({ customer }: { customer: Customer }) {
  const { t } = useTranslation()
  const rows: { label: string; value: string | null; ltr?: boolean }[] = [
    { label: t('customers.fields.contact'), value: customer.contact_person },
    { label: t('customers.fields.phone'), value: customer.phone, ltr: true },
    { label: t('customers.fields.email'), value: customer.email, ltr: true },
    { label: t('customers.fields.address'), value: customer.address },
  ]
  return (
    <Card withBorder>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {rows.map((row) => (
          <div key={row.label}>
            <Text size="xs" c="dimmed">
              {row.label}
            </Text>
            <Text style={{ whiteSpace: 'pre-line' }}>
              {!row.value ? '—' : row.ltr ? <Ltr>{row.value}</Ltr> : <bdi>{row.value}</bdi>}
            </Text>
          </div>
        ))}
      </SimpleGrid>
    </Card>
  )
}

function Totals({ customerId }: { customerId: number }) {
  const { t, i18n } = useTranslation()
  // Under 'delivery-notes': confirming or cancelling a note refreshes the totals.
  const totals = useQuery({
    queryKey: ['delivery-notes', 'customer-totals', customerId],
    queryFn: () => getCustomerTotals(customerId),
  })
  if (totals.isPending) return <Loader size="sm" />
  if (totals.isError) return <Alert color="red" title={errorMessage(t, totals.error)} />

  const data = totals.data
  const sar = (value: string) => `${formatMoney(value)} ${t('item.sar')}`
  const stats: { label: string; value: ReactNode }[] = [
    { label: t('customer.totals.deliveries'), value: data.delivery_notes },
    { label: t('customer.totals.sales'), value: sar(data.sales) },
    { label: t('customer.totals.profit'), value: sar(data.profit) },
    {
      label: t('customer.totals.lastDelivery'),
      value: data.last_delivery_date ? formatDate(data.last_delivery_date, i18n.language) : '—',
    },
  ]
  return (
    <Stack gap={4}>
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
      <Text size="xs" c="dimmed">
        {t('customer.totals.note')}
      </Text>
    </Stack>
  )
}

function History({ customerId }: { customerId: number }) {
  const { t } = useTranslation()
  const { notes, rows } = useDeliveryNoteList({ customerId })

  if (notes.isPending) return <Loader />
  if (notes.isError) return <Alert color="red" title={errorMessage(t, notes.error)} />
  if (rows.length === 0) return <Text c="dimmed">{t('customer.noDeliveries')}</Text>
  return (
    <>
      <NotesTable notes={rows} showCustomer={false} />
      {notes.hasNextPage && (
        <Button
          variant="default"
          onClick={() => void notes.fetchNextPage()}
          loading={notes.isFetchingNextPage}
          style={{ alignSelf: 'center' }}
        >
          {t('common.loadMore')}
        </Button>
      )}
    </>
  )
}
