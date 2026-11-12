import {
  ActionIcon,
  Alert,
  Anchor,
  Button,
  Group,
  Loader,
  Menu,
  SegmentedControl,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { IconDots, IconPlus } from '@tabler/icons-react'
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import {
  type DeliveryNoteStatus,
  type DeliveryNoteSummary,
  deleteDeliveryNote,
  listDeliveryNotes,
} from '../../api/deliveryNotes'
import { errorMessage } from '../../api/errors'
import { useCan } from '../../auth/useMe'
import { ConfirmModal } from '../../components/ConfirmModal'
import { formatDate, formatMoney } from '../../format'
import { StatusBadge } from './StatusBadge'

type Filter = DeliveryNoteStatus | 'all'

export function DeliveryNotesPage() {
  const { t } = useTranslation()
  const can = useCan()
  const [filter, setFilter] = useState<Filter>('all')
  const status = filter === 'all' ? undefined : filter

  const notes = useInfiniteQuery({
    queryKey: ['delivery-notes', { status }],
    queryFn: ({ pageParam }) => listDeliveryNotes({ status, beforeId: pageParam }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (lastPage) => lastPage.next_before_id ?? undefined,
  })
  const rows = notes.data?.pages.flatMap((page) => page.items) ?? []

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
        value={filter}
        onChange={(value) => setFilter(value as Filter)}
        data={[
          { value: 'all', label: t('deliveryNotes.filter.all') },
          { value: 'draft', label: t('deliveryNotes.statuses.draft') },
          { value: 'confirmed', label: t('deliveryNotes.statuses.confirmed') },
          { value: 'cancelled', label: t('deliveryNotes.statuses.cancelled') },
        ]}
      />

      {notes.isPending ? (
        <Loader />
      ) : notes.isError ? (
        <Alert color="red" title={errorMessage(t, notes.error)}>
          <Button variant="light" color="red" size="xs" onClick={() => void notes.refetch()}>
            {t('common.retry')}
          </Button>
        </Alert>
      ) : rows.length === 0 ? (
        <Text c="dimmed">{status ? t('deliveryNotes.noMatches') : t('deliveryNotes.empty')}</Text>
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

function NotesTable({ notes }: { notes: DeliveryNoteSummary[] }) {
  const { t, i18n } = useTranslation()
  const can = useCan()
  const queryClient = useQueryClient()
  const [deleting, setDeleting] = useState<DeliveryNoteSummary | null>(null)

  const remove = useMutation({
    mutationFn: (note: DeliveryNoteSummary) => deleteDeliveryNote(note.id),
    onSuccess: () => {
      setDeleting(null)
      void queryClient.invalidateQueries({ queryKey: ['delivery-notes'] })
      notifications.show({ message: t('deliveryNotes.deleted') })
    },
    onError: (error) => notifications.show({ color: 'red', message: errorMessage(t, error) }),
  })

  return (
    <>
      <Table.ScrollContainer minWidth={720}>
        <Table highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('deliveryNotes.columns.number')}</Table.Th>
              <Table.Th>{t('deliveryNotes.columns.date')}</Table.Th>
              <Table.Th>{t('deliveryNotes.columns.customer')}</Table.Th>
              <Table.Th>{t('deliveryNotes.columns.po')}</Table.Th>
              <Table.Th ta="end">{t('deliveryNotes.columns.lines')}</Table.Th>
              <Table.Th ta="end">{t('deliveryNotes.columns.total')}</Table.Th>
              <Table.Th>{t('deliveryNotes.columns.status')}</Table.Th>
              <Table.Th aria-label={t('common.actions')} />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {notes.map((note) => (
              <Table.Tr key={note.id} c={note.status === 'cancelled' ? 'dimmed' : undefined}>
                <Table.Td fw={500}>
                  <Anchor
                    component={Link}
                    to={`/delivery-notes/${note.id}`}
                    size="sm"
                    c={note.number === null ? 'dimmed' : undefined}
                  >
                    {note.number ?? t('deliveryNotes.draft')}
                  </Anchor>
                </Table.Td>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>
                  {formatDate(note.delivery_date, i18n.language)}
                </Table.Td>
                <Table.Td dir="auto">{note.customer_name}</Table.Td>
                <Table.Td dir="ltr">{note.po_number}</Table.Td>
                <Table.Td ta="end">{note.line_count}</Table.Td>
                <Table.Td ta="end">{formatMoney(note.total)}</Table.Td>
                <Table.Td>
                  <StatusBadge status={note.status} />
                </Table.Td>
                <Table.Td>
                  {note.status === 'draft' && can('delivery_notes.edit') && (
                    <Menu position="bottom-end">
                      <Menu.Target>
                        <ActionIcon
                          variant="subtle"
                          color="gray"
                          aria-label={`${t('common.actions')} ${note.po_number}`}
                        >
                          <IconDots size={16} />
                        </ActionIcon>
                      </Menu.Target>
                      <Menu.Dropdown>
                        <Menu.Item component={Link} to={`/delivery-notes/${note.id}/edit`}>
                          {t('common.edit')}
                        </Menu.Item>
                        <Menu.Item color="red" onClick={() => setDeleting(note)}>
                          {t('common.delete')}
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
        opened={deleting !== null}
        title={t('deliveryNotes.confirmDelete.title')}
        message={
          deleting
            ? t('deliveryNotes.confirmDelete.body', { customer: deleting.customer_name, po: deleting.po_number })
            : ''
        }
        confirmLabel={t('common.delete')}
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting)}
        onCancel={() => setDeleting(null)}
      />
    </>
  )
}
