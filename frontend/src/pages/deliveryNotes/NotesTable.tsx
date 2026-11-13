import { ActionIcon, Anchor, Menu, Table } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { IconDots } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { type DeliveryNoteSummary, deleteDeliveryNote } from '../../api/deliveryNotes'
import { errorMessage } from '../../api/errors'
import { useCan } from '../../auth/useMe'
import { isolate } from '../../bidi'
import { ConfirmModal } from '../../components/ConfirmModal'
import { Ltr } from '../../components/Ltr'

import { formatDate, formatMoney } from '../../format'
import { StatusBadge } from './StatusBadge'

/** Delivery notes in a table; drafts get an edit/delete menu. */
export function NotesTable({
  notes,
  showCustomer = true,
}: {
  notes: DeliveryNoteSummary[]
  showCustomer?: boolean
}) {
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
              {showCustomer && <Table.Th>{t('deliveryNotes.columns.customer')}</Table.Th>}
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
                {showCustomer && (
                  <Table.Td>
                    <Anchor component={Link} to={`/customers/${note.customer.id}`} size="sm" dir="auto">
                      {note.customer_name}
                    </Anchor>
                  </Table.Td>
                )}
                <Table.Td>
                  <Ltr>{note.po_number}</Ltr>
                </Table.Td>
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
            ? t('deliveryNotes.confirmDelete.body', {
                customer: isolate(deleting.customer_name),
                po: isolate(deleting.po_number),
              })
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
