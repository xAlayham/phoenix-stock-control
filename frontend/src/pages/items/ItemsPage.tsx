import {
  ActionIcon,
  Alert,
  Anchor,
  Badge,
  Button,
  Group,
  Loader,
  Menu,
  Modal,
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
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { errorMessage } from '../../api/errors'
import { type Item, type ItemWithStock, listItems, setItemActive } from '../../api/items'
import { formatCost, formatQuantity } from '../../format'
import { ItemFormModal } from './ItemFormModal'

export function ItemsPage() {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [debouncedSearch] = useDebouncedValue(search.trim(), 300)
  const [showInactive, setShowInactive] = useState(false)
  // undefined: form closed; null: creating; an item: editing it
  const [editing, setEditing] = useState<Item | null | undefined>(undefined)

  const items = useQuery({
    queryKey: ['items', { q: debouncedSearch, showInactive }],
    queryFn: () => listItems({ q: debouncedSearch, includeInactive: showInactive }),
  })

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t('nav.items')}</Title>
        <Button leftSection={<IconPlus size={16} />} onClick={() => setEditing(null)}>
          {t('items.new')}
        </Button>
      </Group>

      <Group>
        <TextInput
          aria-label={t('common.search')}
          placeholder={t('items.searchPlaceholder')}
          leftSection={<IconSearch size={16} />}
          value={search}
          onChange={(event) => setSearch(event.currentTarget.value)}
          w={260}
        />
        <Switch
          label={t('common.showInactive')}
          checked={showInactive}
          onChange={(event) => setShowInactive(event.currentTarget.checked)}
        />
      </Group>

      {items.isPending ? (
        <Loader />
      ) : items.isError ? (
        <Alert color="red" title={errorMessage(t, items.error)}>
          <Button variant="light" color="red" size="xs" onClick={() => void items.refetch()}>
            {t('common.retry')}
          </Button>
        </Alert>
      ) : items.data.length === 0 ? (
        <Text c="dimmed">{debouncedSearch ? t('items.noMatches') : t('items.empty')}</Text>
      ) : (
        <ItemsTable items={items.data} onEdit={setEditing} />
      )}

      {editing !== undefined && (
        <ItemFormModal
          // A new key per item gives the form fresh initial values each time
          key={editing?.id ?? 'new'}
          item={editing}
          opened
          onClose={() => setEditing(undefined)}
        />
      )}
    </Stack>
  )
}

function ItemsTable({
  items,
  onEdit,
}: {
  items: ItemWithStock[]
  onEdit: (item: Item) => void
}) {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const arabic = i18n.language === 'ar'

  // Deactivating asks first; activating is harmless and happens straight away.
  const [confirming, setConfirming] = useState<ItemWithStock | null>(null)

  const toggleActive = useMutation({
    mutationFn: (item: Item) => setItemActive(item.id, !item.is_active),
    onSuccess: (saved) => {
      setConfirming(null)
      void queryClient.invalidateQueries({ queryKey: ['items'] })
      notifications.show({
        message: t(saved.is_active ? 'items.activated' : 'items.deactivated', { code: saved.code }),
      })
    },
    onError: (error) => notifications.show({ color: 'red', message: errorMessage(t, error) }),
  })

  return (
    <>
      <Table.ScrollContainer minWidth={640}>
        <Table highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('items.columns.code')}</Table.Th>
              <Table.Th>{t('items.columns.name')}</Table.Th>
              <Table.Th ta="end">{t('items.columns.stock')}</Table.Th>
              <Table.Th ta="end">{t('items.columns.minimum')}</Table.Th>
              <Table.Th ta="end">{t('items.columns.averageCost')}</Table.Th>
              <Table.Th />
              <Table.Th aria-label={t('common.actions')} />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {items.map((item) => (
              <Table.Tr
                key={item.id}
                bg={item.is_low_stock ? 'var(--mantine-color-red-light)' : undefined}
                c={item.is_active ? undefined : 'dimmed'}
              >
                <Table.Td>{item.code}</Table.Td>
                <Table.Td>
                  <Anchor component={Link} to={`/items/${item.id}`} size="sm" fw={500}>
                    {arabic ? item.name_ar : item.name_en}
                  </Anchor>
                  <Text size="xs" c="dimmed">
                    {arabic ? item.name_en : item.name_ar}
                  </Text>
                </Table.Td>
                <Table.Td ta="end">
                  {formatQuantity(item.stock_quantity)} {item.unit.code}
                </Table.Td>
                <Table.Td ta="end">{formatQuantity(item.min_stock_level)}</Table.Td>
                <Table.Td ta="end">{formatCost(item.average_cost)}</Table.Td>
                <Table.Td>
                  <Group gap={4}>
                    {item.is_low_stock && (
                      <Badge color="red" variant="filled" size="sm">
                        {t('items.lowStock')}
                      </Badge>
                    )}
                    {!item.is_active && (
                      <Badge color="gray" size="sm">
                        {t('common.inactive')}
                      </Badge>
                    )}
                  </Group>
                </Table.Td>
                <Table.Td>
                  <Menu position="bottom-end">
                    <Menu.Target>
                      <ActionIcon
                        variant="subtle"
                        color="gray"
                        aria-label={`${t('common.actions')} ${item.code}`}
                      >
                        <IconDots size={16} />
                      </ActionIcon>
                    </Menu.Target>
                    <Menu.Dropdown>
                      <Menu.Item onClick={() => onEdit(item)}>{t('common.edit')}</Menu.Item>
                      <Menu.Item
                        onClick={() =>
                          item.is_active ? setConfirming(item) : toggleActive.mutate(item)
                        }
                      >
                        {item.is_active ? t('common.deactivate') : t('common.activate')}
                      </Menu.Item>
                    </Menu.Dropdown>
                  </Menu>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>

      <Modal
        opened={confirming !== null}
        onClose={() => setConfirming(null)}
        title={t('items.confirmDeactivate.title', { code: confirming?.code })}
      >
        {confirming && (
          <Stack>
            <Text size="sm">
              {t('items.confirmDeactivate.body', {
                name: arabic ? confirming.name_ar : confirming.name_en,
              })}
            </Text>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setConfirming(null)}>
                {t('common.cancel')}
              </Button>
              <Button
                color="red"
                loading={toggleActive.isPending}
                onClick={() => toggleActive.mutate(confirming)}
              >
                {t('common.deactivate')}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </>
  )
}
