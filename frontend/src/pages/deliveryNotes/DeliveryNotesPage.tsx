import {
  Alert,
  Button,
  Group,
  Loader,
  SegmentedControl,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { IconPlus, IconX } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { type Customer, getCustomer, listCustomers } from '../../api/customers'
import { type DeliveryNoteFilters, type DeliveryNoteStatus } from '../../api/deliveryNotes'
import { errorMessage } from '../../api/errors'
import { useCan } from '../../auth/useMe'
import { NotesTable } from './NotesTable'
import { useDeliveryNoteList } from './useDeliveryNoteList'

const STATUSES: DeliveryNoteStatus[] = ['draft', 'confirmed', 'cancelled']

/**
 * The filters live in the address (?status=&customer=&from=&to=), so going
 * into a note and back keeps them, and a filtered list can be bookmarked.
 */
function useFilters() {
  const [params, setParams] = useSearchParams()
  const status = params.get('status')
  const customer = Number(params.get('customer'))
  const filters: DeliveryNoteFilters = {
    status: STATUSES.includes(status as DeliveryNoteStatus)
      ? (status as DeliveryNoteStatus)
      : undefined,
    customerId: Number.isInteger(customer) && customer > 0 ? customer : undefined,
    dateFrom: params.get('from') || undefined,
    dateTo: params.get('to') || undefined,
  }
  function set(name: 'status' | 'customer' | 'from' | 'to', value: string | undefined) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value) next.set(name, value)
        else next.delete(name)
        return next
      },
      { replace: true }, // filtering isn't a new page for the back button
    )
  }
  return { filters, set, clear: () => setParams({}, { replace: true }) }
}

export function DeliveryNotesPage() {
  const { t } = useTranslation()
  const can = useCan()
  const { filters, set, clear } = useFilters()
  const backwards =
    filters.dateFrom !== undefined && filters.dateTo !== undefined && filters.dateFrom > filters.dateTo
  const { notes, rows } = useDeliveryNoteList(filters, !backwards)
  const filtered = Object.values(filters).some((value) => value !== undefined)

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t('nav.deliveryNotes')}</Title>
        {can('delivery_notes.edit') && (
          <Button component={Link} to="/delivery-notes/new" leftSection={<IconPlus size={16} />}>
            {t('deliveryNotes.new')}
          </Button>
        )}
      </Group>

      <SegmentedControl
        style={{ alignSelf: 'flex-start' }}
        value={filters.status ?? 'all'}
        onChange={(value) => set('status', value === 'all' ? undefined : value)}
        data={[
          { value: 'all', label: t('deliveryNotes.filter.all') },
          ...STATUSES.map((status) => ({ value: status, label: t(`deliveryNotes.statuses.${status}`) })),
        ]}
      />
      <Group align="flex-end" gap="sm">
        <CustomerFilter
          value={filters.customerId}
          onChange={(id) => set('customer', id === undefined ? undefined : String(id))}
        />
        <TextInput
          type="date"
          label={t('deliveryNotes.filter.from')}
          value={filters.dateFrom ?? ''}
          onChange={(event) => set('from', event.currentTarget.value)}
          w={160}
        />
        <TextInput
          type="date"
          label={t('deliveryNotes.filter.to')}
          value={filters.dateTo ?? ''}
          onChange={(event) => set('to', event.currentTarget.value)}
          error={backwards ? t('deliveryNotes.filter.backwards') : undefined}
          w={160}
        />
        {filtered && (
          <Button variant="subtle" leftSection={<IconX size={14} />} onClick={clear}>
            {t('deliveryNotes.filter.clear')}
          </Button>
        )}
      </Group>

      {backwards ? null : notes.isPending ? (
        <Loader />
      ) : notes.isError ? (
        <Alert color="red" title={errorMessage(t, notes.error)}>
          <Button variant="light" color="red" size="xs" onClick={() => void notes.refetch()}>
            {t('common.retry')}
          </Button>
        </Alert>
      ) : rows.length === 0 ? (
        <Text c="dimmed">{filtered ? t('deliveryNotes.noMatches') : t('deliveryNotes.empty')}</Text>
      ) : (
        <>
          <NotesTable notes={rows} />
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
      )}
    </Stack>
  )
}

const customerLabel = (customer: Pick<Customer, 'code' | 'name'>) =>
  `${customer.code} · ${customer.name}`

/** Pick one customer (inactive ones too: their old notes still count), searched on the server. */
function CustomerFilter({
  value,
  onChange,
}: {
  value: number | undefined
  onChange: (id: number | undefined) => void
}) {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [debounced] = useDebouncedValue(search.trim(), 300)
  const results = useQuery({
    // Not the customers page's key: that one holds pages of results, this a plain list.
    queryKey: ['customers', { q: debounced, showInactive: true }, 'options'],
    queryFn: () => listCustomers({ q: debounced, includeInactive: true }),
  })
  // The chosen customer may not be among the results (e.g. after a reload).
  const chosen = useQuery({
    queryKey: ['customers', value],
    queryFn: () => getCustomer(value as number),
    enabled: value !== undefined,
  })
  const options = new Map<string, string>()
  if (chosen.data) options.set(String(chosen.data.id), customerLabel(chosen.data))
  for (const customer of results.data ?? []) options.set(String(customer.id), customerLabel(customer))

  return (
    <Select
      label={t('deliveryNotes.filter.customer')}
      placeholder={t('deliveryNotes.filter.anyCustomer')}
      searchable
      clearable
      data={[...options].map(([id, label]) => ({ value: id, label }))}
      value={value === undefined ? null : String(value)}
      onChange={(id) => onChange(id ? Number(id) : undefined)}
      searchValue={search}
      onSearchChange={setSearch}
      nothingFoundMessage={t('customers.noMatches')}
      w={260}
    />
  )
}
