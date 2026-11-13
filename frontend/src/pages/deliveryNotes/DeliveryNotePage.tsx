import {
  Alert,
  Anchor,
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
import { notifications } from '@mantine/notifications'
import { IconArrowBack, IconPrinter } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '../../api/client'
import {
  type DeliveryNote,
  type Shortage,
  cancelDeliveryNote,
  confirmDeliveryNote,
  deleteDeliveryNote,
  deliveryNotePdfUrl,
  getDeliveryNote,
} from '../../api/deliveryNotes'
import { errorMessage } from '../../api/errors'
import { useCan } from '../../auth/useMe'
import { isolate } from '../../bidi'
import { ConfirmModal } from '../../components/ConfirmModal'
import { Ltr } from '../../components/Ltr'

import { businessTodayIso, formatCost, formatDate, formatMoney, formatQuantity } from '../../format'
import { CancelNoteModal } from './CancelNoteModal'
import { StatusBadge } from './StatusBadge'

type Dialog = 'confirm' | 'cancel' | 'delete' | null

export function DeliveryNotePage() {
  const { t } = useTranslation()
  const noteId = Number(useParams().noteId)
  const note = useQuery({
    queryKey: ['delivery-notes', noteId],
    queryFn: () => getDeliveryNote(noteId),
  })

  const back = (
    <Anchor component={Link} to="/delivery-notes" size="sm">
      <Group gap={4}>
        <IconArrowBack size={14} />
        {t('nav.deliveryNotes')}
      </Group>
    </Anchor>
  )

  if (note.isPending) return <Loader />
  if (note.isError) {
    const missing = note.error instanceof ApiError && note.error.code === 'delivery_note_not_found'
    return (
      <Stack>
        {back}
        <Alert
          color="red"
          title={missing ? t('deliveryNotes.page.notFound') : errorMessage(t, note.error)}
        />
      </Stack>
    )
  }
  return (
    <Stack>
      {back}
      <NoteView note={note.data} />
    </Stack>
  )
}

function NoteView({ note }: { note: DeliveryNote }) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const can = useCan()
  const [dialog, setDialog] = useState<Dialog>(null)
  // Shortages from the last failed confirmation, by item id, shown on each line.
  const [shortages, setShortages] = useState<Map<number, Shortage>>(new Map())
  const [inactiveCodes, setInactiveCodes] = useState<number[]>([])
  // One key per action on this page: a retry (or double click) of the same
  // confirmation or cancellation is answered from the server's memory.
  const [confirmKey] = useState(() => crypto.randomUUID())
  const [cancelKey] = useState(() => crypto.randomUUID())

  function refresh() {
    // Stock moved: every item list and item page must reload too.
    void queryClient.invalidateQueries({ queryKey: ['delivery-notes'] })
    void queryClient.invalidateQueries({ queryKey: ['items'] })
  }

  const confirm = useMutation({
    mutationFn: () => confirmDeliveryNote(note.id, confirmKey),
    onSuccess: (confirmed) => {
      setDialog(null)
      setShortages(new Map())
      setInactiveCodes([])
      refresh()
      notifications.show({
        color: 'green',
        message: t('deliveryNotes.page.confirmed', { number: confirmed.number }),
      })
    },
    onError: (error) => {
      setDialog(null)
      if (error instanceof ApiError && error.code === 'insufficient_stock') {
        const short = error.details as Shortage[]
        setShortages(new Map(short.map((line) => [line.item_id, line])))
      } else if (error instanceof ApiError && error.code === 'item_inactive') {
        setInactiveCodes((error.details as { item_codes: number[] }).item_codes)
      } else {
        notifications.show({ color: 'red', message: errorMessage(t, error) })
      }
    },
  })

  const cancel = useMutation({
    mutationFn: (reason: string) => cancelDeliveryNote(note.id, reason, cancelKey),
    onSuccess: (cancelled) => {
      setDialog(null)
      refresh()
      notifications.show({
        message: t('deliveryNotes.page.cancelled', { number: cancelled.number }),
      })
    },
    onError: (error) => {
      setDialog(null)
      notifications.show({ color: 'red', message: errorMessage(t, error) })
    },
  })

  const remove = useMutation({
    mutationFn: () => deleteDeliveryNote(note.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['delivery-notes'] })
      notifications.show({ message: t('deliveryNotes.deleted') })
      void navigate('/delivery-notes')
    },
    onError: (error) => notifications.show({ color: 'red', message: errorMessage(t, error) }),
  })

  const isDraft = note.status === 'draft'
  const isConfirmed = note.status === 'confirmed'
  const showCosts = note.total_cost !== null

  return (
    <>
      <Group justify="space-between" align="flex-start">
        <Group gap="sm">
          <Title order={2}>
            {note.number === null
              ? t('deliveryNotes.page.draftTitle')
              : t('deliveryNotes.page.title', { number: note.number })}
          </Title>
          <StatusBadge status={note.status} />
        </Group>
        <Group>
          {isDraft && can('delivery_notes.edit') && (
            <>
              <Button variant="default" component={Link} to={`/delivery-notes/${note.id}/edit`}>
                {t('common.edit')}
              </Button>
              <Button variant="subtle" color="red" onClick={() => setDialog('delete')}>
                {t('common.delete')}
              </Button>
            </>
          )}
          {isDraft && can('delivery_notes.confirm') && (
            <Button onClick={() => setDialog('confirm')} loading={confirm.isPending}>
              {t('deliveryNotes.page.actions.confirm')}
            </Button>
          )}
          {!isDraft && (
            <Button
              variant="default"
              component="a"
              href={deliveryNotePdfUrl(note.id)}
              target="_blank"
              rel="noopener"
              leftSection={<IconPrinter size={16} />}
            >
              {t('deliveryNotes.page.actions.print')}
            </Button>
          )}
          {isConfirmed && can('delivery_notes.cancel') && (
            <Button color="red" variant="light" onClick={() => setDialog('cancel')}>
              {t('deliveryNotes.page.actions.cancel')}
            </Button>
          )}
        </Group>
      </Group>

      {note.status === 'cancelled' && note.cancelled_at && (
        <Alert color="red" variant="light">
          {t('deliveryNotes.page.cancelledNote', {
            // The day it was cancelled, in Riyadh (the timestamp is UTC).
            date: formatDate(businessTodayIso(new Date(note.cancelled_at)), i18n.language),
            reason: isolate(note.cancellation_reason ?? ''),
          })}
        </Alert>
      )}
      {shortages.size > 0 && (
        <Alert color="red" title={t('deliveryNotes.page.shortTitle')} />
      )}
      {inactiveCodes.length > 0 && (
        <Alert color="red">
          {t('deliveryNotes.page.inactiveItems', { codes: inactiveCodes.join(', ') })}
        </Alert>
      )}

      <Card withBorder>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Detail label={t('deliveryNotes.page.details.customer')} value={note.customer_name} />
          <Detail label={t('deliveryNotes.page.details.po')} value={note.po_number} ltr />
          <Detail
            label={t('deliveryNotes.page.details.date')}
            value={formatDate(note.delivery_date, i18n.language)}
          />
          <Detail
            label={t('deliveryNotes.page.details.location')}
            value={note.delivery_location ?? '—'}
          />
        </SimpleGrid>
      </Card>

      <Table.ScrollContainer minWidth={showCosts ? 760 : 560}>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('deliveryNotes.page.lineColumns.srNo')}</Table.Th>
              <Table.Th>{t('deliveryNotes.page.lineColumns.item')}</Table.Th>
              <Table.Th ta="end">{t('deliveryNotes.page.lineColumns.quantity')}</Table.Th>
              <Table.Th ta="end">{t('deliveryNotes.page.lineColumns.unitPrice')}</Table.Th>
              <Table.Th ta="end">{t('deliveryNotes.page.lineColumns.lineTotal')}</Table.Th>
              {showCosts && <Table.Th ta="end">{t('deliveryNotes.page.lineColumns.cost')}</Table.Th>}
              {showCosts && <Table.Th ta="end">{t('deliveryNotes.page.lineColumns.profit')}</Table.Th>}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {note.lines.map((line) => {
              const short = shortages.get(line.item.id)
              return (
                <Table.Tr key={line.line_no} bg={short ? 'var(--mantine-color-red-light)' : undefined}>
                  <Table.Td>{line.item.code}</Table.Td>
                  <Table.Td>
                    <Text size="sm">{i18n.language === 'ar' ? line.item.name_ar : line.item.name_en}</Text>
                    {short && (
                      <Text size="xs" c="red.8">
                        {t('deliveryNotes.page.shortLine', {
                          requested: `${formatQuantity(short.requested)} ${line.item.unit.code}`,
                          available: `${formatQuantity(short.available)} ${line.item.unit.code}`,
                        })}
                      </Text>
                    )}
                  </Table.Td>
                  <Table.Td ta="end">
                    {formatQuantity(line.quantity)} {line.item.unit.code}
                  </Table.Td>
                  <Table.Td ta="end">{formatCost(line.unit_price)}</Table.Td>
                  <Table.Td ta="end">{formatMoney(line.line_total)}</Table.Td>
                  {showCosts && <Table.Td ta="end">{formatMoney(line.cost ?? '0')}</Table.Td>}
                  {showCosts && (
                    <Table.Td ta="end" c={Number(line.profit) < 0 ? 'red.8' : undefined}>
                      <Ltr>{formatMoney(line.profit ?? '0')}</Ltr>
                    </Table.Td>
                  )}
                </Table.Tr>
              )
            })}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>

      <Group justify="flex-end" gap="xl">
        <Total label={t('deliveryNotes.page.totals.total')} value={note.total} />
        {showCosts && <Total label={t('deliveryNotes.page.totals.cost')} value={note.total_cost} />}
        {showCosts && <Total label={t('deliveryNotes.page.totals.profit')} value={note.profit} />}
      </Group>

      <ConfirmModal
        opened={dialog === 'confirm'}
        title={t('deliveryNotes.page.confirmDialog.title')}
        message={t('deliveryNotes.page.confirmDialog.body')}
        confirmLabel={t('deliveryNotes.page.actions.confirm')}
        color="orange"
        loading={confirm.isPending}
        onConfirm={() => confirm.mutate()}
        onCancel={() => setDialog(null)}
      />
      <ConfirmModal
        opened={dialog === 'delete'}
        title={t('deliveryNotes.confirmDelete.title')}
        message={t('deliveryNotes.confirmDelete.body', {
          customer: isolate(note.customer_name),
          po: isolate(note.po_number),
        })}
        confirmLabel={t('common.delete')}
        loading={remove.isPending}
        onConfirm={() => remove.mutate()}
        onCancel={() => setDialog(null)}
      />
      {dialog === 'cancel' && (
        <CancelNoteModal
          number={note.number}
          loading={cancel.isPending}
          onCancelNote={(reason) => cancel.mutate(reason)}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  )
}

function Detail({ label, value, ltr }: { label: string; value: string; ltr?: boolean }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text>{ltr ? <Ltr>{value}</Ltr> : <bdi>{value}</bdi>}</Text>
    </div>
  )
}

function Total({ label, value }: { label: string; value: string | null }) {
  const { t } = useTranslation()
  return (
    <div>
      <Text size="xs" c="dimmed" ta="end">
        {label}
      </Text>
      <Text fw={600} ta="end">
        {/* One piece, so a negative profit keeps its minus sign in front in Arabic. */}
        <Ltr>{`${formatMoney(value ?? '0')} ${t('item.sar')}`}</Ltr>
      </Text>
    </div>
  )
}
