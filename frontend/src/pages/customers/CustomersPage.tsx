import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Menu,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { IconDots, IconPlus, IconSearch } from '@tabler/icons-react'
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import {
  CUSTOMERS_PAGE_SIZE,
  type Customer,
  listCustomers,
  setCustomerActive,
} from '../../api/customers'
import { errorMessage } from '../../api/errors'
import { useCan } from '../../auth/useMe'
import { isolate } from '../../bidi'
import { ConfirmModal } from '../../components/ConfirmModal'
import { Ltr } from '../../components/Ltr'

import { CustomerFormModal } from './CustomerFormModal'

export function CustomersPage() {
  const { t } = useTranslation()
  const can = useCan()
  const [search, setSearch] = useState('')
  const [debouncedSearch] = useDebouncedValue(search.trim(), 300)
  const [showInactive, setShowInactive] = useState(false)
  // undefined: form closed; null: creating; a customer: editing them
  const [editing, setEditing] = useState<Customer | null | undefined>(undefined)

  const customers = useInfiniteQuery({
    queryKey: ['customers', { q: debouncedSearch, showInactive }],
    queryFn: ({ pageParam }) =>
      listCustomers({ q: debouncedSearch, includeInactive: showInactive, offset: pageParam }),
    initialPageParam: 0,
    // A full page means there may be more; the next page starts after everything loaded so far.
    getNextPageParam: (lastPage, pages) =>
      lastPage.length === CUSTOMERS_PAGE_SIZE ? pages.length * CUSTOMERS_PAGE_SIZE : undefined,
  })
  const rows = customers.data?.pages.flat() ?? []

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t('nav.customers')}</Title>
        {can('customers.manage') && (
          <Button leftSection={<IconPlus size={16} />} onClick={() => setEditing(null)}>
            {t('customers.new')}
          </Button>
        )}
      </Group>

      <Group>
        <TextInput
          aria-label={t('common.search')}
          placeholder={t('customers.searchPlaceholder')}
          leftSection={<IconSearch size={16} />}
          value={search}
          onChange={(event) => setSearch(event.currentTarget.value)}
          w={300}
        />
        <Switch
          label={t('common.showInactive')}
          checked={showInactive}
          onChange={(event) => setShowInactive(event.currentTarget.checked)}
        />
      </Group>

      {customers.isPending ? (
        <Loader />
      ) : customers.isError ? (
        <Alert color="red" title={errorMessage(t, customers.error)}>
          <Button variant="light" color="red" size="xs" onClick={() => void customers.refetch()}>
            {t('common.retry')}
          </Button>
        </Alert>
      ) : rows.length === 0 ? (
        <Text c="dimmed">{debouncedSearch ? t('customers.noMatches') : t('customers.empty')}</Text>
      ) : (
        <>
          <CustomersTable customers={rows} onEdit={setEditing} />
          {customers.hasNextPage && (
            <Button
              variant="default"
              onClick={() => void customers.fetchNextPage()}
              loading={customers.isFetchingNextPage}
              style={{ alignSelf: 'center' }}
            >
              {t('common.loadMore')}
            </Button>
          )}
        </>
      )}

      {editing !== undefined && (
        <CustomerFormModal
          key={editing?.id ?? 'new'}
          customer={editing}
          onClose={() => setEditing(undefined)}
        />
      )}
    </Stack>
  )
}

function CustomersTable({
  customers,
  onEdit,
}: {
  customers: Customer[]
  onEdit: (customer: Customer) => void
}) {
  const { t } = useTranslation()
  const can = useCan()
  const queryClient = useQueryClient()
  // Deactivating asks first; activating is harmless and happens straight away.
  const [confirming, setConfirming] = useState<Customer | null>(null)

  const toggleActive = useMutation({
    mutationFn: (customer: Customer) => setCustomerActive(customer.id, !customer.is_active),
    onSuccess: (saved) => {
      setConfirming(null)
      void queryClient.invalidateQueries({ queryKey: ['customers'] })
      notifications.show({
        message: t(saved.is_active ? 'customers.activated' : 'customers.deactivated', {
          code: saved.code,
        }),
      })
    },
    onError: (error) => notifications.show({ color: 'red', message: errorMessage(t, error) }),
  })

  return (
    <>
      <Table.ScrollContainer minWidth={720}>
        <Table highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('customers.columns.code')}</Table.Th>
              <Table.Th>{t('customers.columns.name')}</Table.Th>
              <Table.Th>{t('customers.columns.contact')}</Table.Th>
              <Table.Th>{t('customers.columns.phone')}</Table.Th>
              <Table.Th>{t('customers.columns.email')}</Table.Th>
              <Table.Th />
              <Table.Th aria-label={t('common.actions')} />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {customers.map((customer) => (
              <Table.Tr key={customer.id} c={customer.is_active ? undefined : 'dimmed'}>
                <Table.Td>{customer.code}</Table.Td>
                <Table.Td>
                  <Anchor component={Link} to={`/customers/${customer.id}`} size="sm" fw={500} dir="auto">
                    {customer.name}
                  </Anchor>
                  {customer.address && (
                    <Text size="xs" c="dimmed" lineClamp={1}>
                      <bdi>{customer.address}</bdi>
                    </Text>
                  )}
                </Table.Td>
                <Table.Td>
                  <bdi>{customer.contact_person}</bdi>
                </Table.Td>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>
                  <Ltr>{customer.phone}</Ltr>
                </Table.Td>
                <Table.Td>
                  <Ltr>{customer.email}</Ltr>
                </Table.Td>
                <Table.Td>
                  {!customer.is_active && (
                    <Badge color="gray" size="sm">
                      {t('common.inactive')}
                    </Badge>
                  )}
                </Table.Td>
                <Table.Td>
                  {can('customers.manage') && (
                    <Menu position="bottom-end">
                      <Menu.Target>
                        <ActionIcon
                          variant="subtle"
                          color="gray"
                          aria-label={`${t('common.actions')} ${customer.code}`}
                        >
                          <IconDots size={16} />
                        </ActionIcon>
                      </Menu.Target>
                      <Menu.Dropdown>
                        <Menu.Item onClick={() => onEdit(customer)}>{t('common.edit')}</Menu.Item>
                        <Menu.Item
                          onClick={() =>
                            customer.is_active ? setConfirming(customer) : toggleActive.mutate(customer)
                          }
                        >
                          {customer.is_active ? t('common.deactivate') : t('common.activate')}
                        </Menu.Item>
                      </Menu.Dropdown>
                    </Menu>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>

      <ConfirmModal
        opened={confirming !== null}
        title={t('customers.confirmDeactivate.title', { code: confirming?.code })}
        message={confirming ? t('customers.confirmDeactivate.body', { name: isolate(confirming.name) }) : ''}
        confirmLabel={t('common.deactivate')}
        loading={toggleActive.isPending}
        onConfirm={() => confirming && toggleActive.mutate(confirming)}
        onCancel={() => setConfirming(null)}
      />
    </>
  )
}
