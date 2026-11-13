import {
  ActionIcon,
  Alert,
  Anchor,
  Autocomplete,
  Button,
  Card,
  Group,
  Loader,
  NumberInput,
  Select,
  Stack,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { useDebouncedValue } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { IconArrowBack, IconPlus, IconTrash } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import { type Customer, getCustomer, listCustomers } from '../../api/customers'
import {
  type CustomerSummary,
  type DeliveryNote,
  type DeliveryNoteInput,
  type LastPrice,
  createDeliveryNote,
  getDeliveryNote,
  getLastPrice,
  updateDeliveryNote,
} from '../../api/deliveryNotes'
import { errorMessage, fieldErrors } from '../../api/errors'
import { listItems } from '../../api/items'
import { isolate } from '../../bidi'
import { businessTodayIso, formatDate, formatMoney, formatQuantity } from '../../format'

export const MAX_LINES = 8 // the client's paper template has room for 8 items

interface LineValues {
  key: string // stable identity for React, since lines can be removed from the middle
  item_id: string | null // Select works with string values
  quantity: number | string
  unit_price: number | string
}

interface Values {
  customer: string // the text in the customer field
  po_number: string
  delivery_date: string
  delivery_location: string
  lines: LineValues[]
}

const newLine = (): LineValues => ({
  key: crypto.randomUUID(),
  item_id: null,
  quantity: '',
  unit_price: '',
})

/**
 * /delivery-notes/new, or /delivery-notes/:noteId/edit for a draft.
 * /delivery-notes/new?customer=5 starts with that customer picked.
 */
export function DeliveryNoteFormPage() {
  const { t } = useTranslation()
  const { noteId } = useParams()
  const id = noteId === undefined ? null : Number(noteId)
  const customerId = Number(useSearchParams()[0].get('customer'))
  const startWith = id === null && Number.isInteger(customerId) && customerId > 0 ? customerId : null
  const existing = useQuery({
    queryKey: ['delivery-notes', id],
    queryFn: () => getDeliveryNote(id as number),
    enabled: id !== null,
  })
  const customer = useQuery({
    queryKey: ['customers', startWith],
    queryFn: () => getCustomer(startWith as number),
    enabled: startWith !== null,
  })

  if (id === null) {
    if (startWith !== null && customer.isPending) return <Loader />
    // An inactive customer can't be picked; start empty instead, as if no one was given.
    const picked = customer.data?.is_active ? customer.data : null
    return <DeliveryNoteForm note={null} customer={picked} />
  }
  if (existing.isPending) return <Loader />
  if (existing.isError) return <Alert color="red" title={errorMessage(t, existing.error)} />
  if (existing.data.status !== 'draft') {
    return (
      <Alert color="yellow">
        {t('deliveryNotes.notDraft', {
          status: t(`deliveryNotes.statuses.${existing.data.status}`),
        })}
      </Alert>
    )
  }
  return <DeliveryNoteForm note={existing.data} />
}

function DeliveryNoteForm({
  note,
  customer = null,
}: {
  note: DeliveryNote | null
  customer?: Customer | null // for a new note: start with this customer picked
}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const arabic = i18n.language === 'ar'
  const isNew = note === null
  // One key for this form: a double submit, or a retry after a lost answer,
  // creates one draft, not two.
  const [idempotencyKey] = useState(() => crypto.randomUUID())
  // The customer picked from the list. Typing anything else clears it, and the
  // typed text is sent as a name instead (found or created by the backend).
  const [picked, setPicked] = useState<CustomerSummary | null>(
    note?.customer ?? (customer && { id: customer.id, code: customer.code, name: customer.name }),
  )
  const [lastPrices, setLastPrices] = useState<Record<string, LastPrice>>({})

  const form = useForm<Values>({
    initialValues: {
      customer: note?.customer.name ?? customer?.name ?? '',
      po_number: note?.po_number ?? '',
      delivery_date: note?.delivery_date ?? businessTodayIso(),
      delivery_location: note?.delivery_location ?? '',
      lines: note
        ? note.lines.map((line) => ({
            key: crypto.randomUUID(),
            item_id: String(line.item.id),
            quantity: Number(line.quantity),
            unit_price: Number(line.unit_price),
          }))
        : [newLine()],
    },
    validate: {
      customer: (value) => (value.trim() ? null : t('validation.required')),
      po_number: (value) => (value.trim() ? null : t('validation.required')),
      delivery_date: (value) => (value ? null : t('validation.required')),
      lines: {
        item_id: (value) => (value ? null : t('validation.required')),
        quantity: (value) =>
          value === '' ? t('validation.required') : Number(value) > 0 ? null : t('validation.positive'),
        unit_price: (value) =>
          value === '' ? t('validation.required') : Number(value) >= 0 ? null : t('validation.notNegative'),
      },
    },
  })

  // Customer suggestions, searched on the server as the user types.
  const [customerSearch] = useDebouncedValue(form.values.customer.trim(), 300)
  const customers = useQuery({
    queryKey: ['customers', { q: customerSearch, showInactive: false }, 'suggestions'],
    queryFn: () => listCustomers({ q: customerSearch }),
  })
  const suggestions = customerOptions(customers.data ?? [])
  const typed = form.values.customer.trim()
  const isNewCustomer =
    typed !== '' &&
    picked === null &&
    customers.isSuccess &&
    !(customers.data ?? []).some((c) => c.name.toLowerCase() === typed.toLowerCase())

  // Active items, shared with the items page's cache.
  const items = useQuery({
    queryKey: ['items', { q: '', showInactive: false }],
    queryFn: () => listItems({}),
  })
  const itemsById = new Map((items.data ?? []).map((item) => [String(item.id), item]))

  /** Fill an empty price with what this customer last paid for the item. */
  async function prefillPrice(lineKey: string, itemId: string | null, customer: CustomerSummary | null) {
    if (!itemId || !customer) return
    const last = await queryClient.fetchQuery({
      queryKey: ['last-price', customer.id, Number(itemId)],
      queryFn: () => getLastPrice(customer.id, Number(itemId)),
    })
    const index = form.getValues().lines.findIndex((line) => line.key === lineKey)
    if (index === -1 || last.unit_price === null) return
    setLastPrices((current) => ({ ...current, [lineKey]: last }))
    if (form.getValues().lines[index].unit_price === '') {
      form.setFieldValue(`lines.${index}.unit_price`, Number(last.unit_price))
    }
  }

  function pickCustomer(label: string) {
    const customer = suggestions.find((option) => option.value === label)?.customer
    if (!customer) return
    const summary = { id: customer.id, code: customer.code, name: customer.name }
    setPicked(summary)
    form.setFieldValue('customer', customer.name)
    for (const line of form.getValues().lines) void prefillPrice(line.key, line.item_id, summary)
  }

  const save = useMutation({
    mutationFn: (values: Values) => {
      const input: DeliveryNoteInput = {
        ...(picked ? { customer_id: picked.id } : { customer_name: values.customer.trim() }),
        po_number: values.po_number.trim(),
        delivery_date: values.delivery_date,
        delivery_location: values.delivery_location.trim(),
        // Strings, so the decimals reach the API exactly as typed.
        lines: values.lines.map((line) => ({
          item_id: Number(line.item_id),
          quantity: String(line.quantity),
          unit_price: String(line.unit_price),
        })),
      }
      return isNew ? createDeliveryNote(input, idempotencyKey) : updateDeliveryNote(note.id, input)
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['delivery-notes'] })
      void queryClient.invalidateQueries({ queryKey: ['customers'] }) // a typed name may be new
      notifications.show({ color: 'green', message: t('deliveryNotes.saved') })
      void navigate(`/delivery-notes/${saved.id}`) // the note page, where it can be confirmed
    },
    onError: (error) => {
      const errors = fieldErrors(t, error)
      // The API's customer fields are both shown on the one customer field.
      for (const field of ['customer_id', 'customer_name']) {
        if (errors[field]) {
          errors.customer = errors[field]
          delete errors[field]
        }
      }
      if (Object.keys(errors).length > 0) form.setErrors(errors)
      else notifications.show({ color: 'red', message: errorMessage(t, error) })
    },
  })

  const lines = form.values.lines
  const total = lines.reduce(
    (sum, line) => sum + (Number(line.quantity) || 0) * (Number(line.unit_price) || 0),
    0,
  )
  const chosen = new Set(lines.map((line) => line.item_id).filter(Boolean))

  return (
    <Stack>
      <Anchor component={Link} to="/delivery-notes" size="sm">
        <Group gap={4}>
          <IconArrowBack size={14} />
          {t('nav.deliveryNotes')}
        </Group>
      </Anchor>
      <Title order={2}>{isNew ? t('deliveryNotes.new') : t('deliveryNotes.editTitle')}</Title>

      <form onSubmit={form.onSubmit((values) => save.mutate(values))} noValidate>
        <Stack>
          <Autocomplete
            label={t('deliveryNotes.fields.customer')}
            placeholder={t('deliveryNotes.fields.customerPlaceholder')}
            description={isNewCustomer ? t('deliveryNotes.fields.newCustomer', { name: isolate(typed) }) : undefined}
            dir="auto"
            required
            data={suggestions.map(({ value }) => value)}
            filter={({ options }) => options} // the server already searched
            {...form.getInputProps('customer')}
            onChange={(value) => {
              // Choosing a suggestion (or typing one exactly) picks that customer;
              // anything else is a typed name.
              if (suggestions.some((option) => option.value === value)) {
                pickCustomer(value)
                return
              }
              form.setFieldValue('customer', value)
              if (picked && value !== picked.name) setPicked(null)
            }}
          />
          <Group grow align="flex-start">
            <TextInput
              label={t('deliveryNotes.fields.po')}
              dir="ltr"
              required
              {...form.getInputProps('po_number')}
            />
            <TextInput
              type="date"
              label={t('deliveryNotes.fields.date')}
              required
              {...form.getInputProps('delivery_date')}
            />
          </Group>
          <Textarea
            label={`${t('deliveryNotes.fields.location')} (${t('common.optional')})`}
            description={t('deliveryNotes.fields.locationHint')}
            dir="auto"
            autosize
            minRows={1}
            {...form.getInputProps('delivery_location')}
          />

          <Title order={4}>{t('deliveryNotes.fields.lines')}</Title>
          {typeof form.errors.lines === 'string' && <Text c="red" size="sm">{form.errors.lines}</Text>}
          {lines.map((line, index) => {
            const item = line.item_id ? itemsById.get(line.item_id) : undefined
            const over = item && Number(line.quantity) > Number(item.stock_quantity)
            const last = lastPrices[line.key]
            return (
              <Card key={line.key} withBorder padding="sm" data-testid={`line-${index + 1}`}>
                <Group align="flex-start" wrap="wrap">
                  <Select
                    label={t('deliveryNotes.fields.item')}
                    placeholder={t('deliveryNotes.fields.itemPlaceholder')}
                    searchable
                    required
                    style={{ flex: '2 1 220px' }}
                    data={(items.data ?? [])
                      .filter((option) => !chosen.has(String(option.id)) || String(option.id) === line.item_id)
                      .map((option) => ({
                        value: String(option.id),
                        label: `${option.code} · ${arabic ? option.name_ar : option.name_en}`,
                      }))}
                    description={
                      item
                        ? t('deliveryNotes.inStock', {
                            quantity: formatQuantity(item.stock_quantity),
                            unit: item.unit.code,
                          })
                        : undefined
                    }
                    {...form.getInputProps(`lines.${index}.item_id`)}
                    onChange={(value) => {
                      form.setFieldValue(`lines.${index}.item_id`, value)
                      void prefillPrice(line.key, value, picked)
                    }}
                  />
                  <NumberInput
                    label={t('deliveryNotes.fields.quantity')}
                    decimalScale={3}
                    allowNegative={false}
                    required
                    style={{ flex: '1 1 110px' }}
                    rightSection={item ? <Text size="xs">{item.unit.code}</Text> : undefined}
                    {...form.getInputProps(`lines.${index}.quantity`)}
                  />
                  <NumberInput
                    label={t('deliveryNotes.fields.unitPrice')}
                    decimalScale={4}
                    allowNegative={false}
                    required
                    style={{ flex: '1 1 130px' }}
                    {...form.getInputProps(`lines.${index}.unit_price`)}
                  />
                  <Stack gap={0} style={{ flex: '0 0 110px' }}>
                    <Text size="sm" fw={500}>
                      {t('deliveryNotes.fields.lineTotal')}
                    </Text>
                    <Text mt={8}>
                      {formatMoney(String((Number(line.quantity) || 0) * (Number(line.unit_price) || 0)))}
                    </Text>
                  </Stack>
                  <ActionIcon
                    variant="subtle"
                    color="red"
                    mt={28}
                    aria-label={t('deliveryNotes.removeLine', { n: index + 1 })}
                    onClick={() => form.removeListItem('lines', index)}
                  >
                    <IconTrash size={16} />
                  </ActionIcon>
                </Group>
                {over && (
                  <Text size="xs" c="orange.8" mt={4}>
                    {t('deliveryNotes.overStock', {
                      quantity: formatQuantity(item.stock_quantity),
                      unit: item.unit.code,
                    })}
                  </Text>
                )}
                {last && last.delivery_note_number !== null && last.delivery_date !== null && (
                  <Text size="xs" c="dimmed" mt={4}>
                    {t('deliveryNotes.lastPrice', {
                      price: formatMoney(last.unit_price as string),
                      number: last.delivery_note_number,
                      date: formatDate(last.delivery_date, i18n.language),
                    })}
                  </Text>
                )}
              </Card>
            )
          })}

          <Group justify="space-between">
            <Button
              variant="light"
              leftSection={<IconPlus size={16} />}
              disabled={lines.length >= MAX_LINES}
              onClick={() => form.insertListItem('lines', newLine())}
            >
              {t('deliveryNotes.addLine')}
            </Button>
            <Text fw={600}>
              {t('deliveryNotes.fields.total')}: {formatMoney(String(total))} {t('item.sar')}
            </Text>
          </Group>
          {lines.length >= MAX_LINES && (
            <Text size="sm" c="dimmed">
              {t('deliveryNotes.maxLines', { max: MAX_LINES })}
            </Text>
          )}

          <Text size="sm" c="dimmed">
            {t('deliveryNotes.draftHint')}
          </Text>
          <Group justify="flex-end">
            <Button variant="default" component={Link} to="/delivery-notes">
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={save.isPending}>
              {t('common.save')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Stack>
  )
}

/**
 * Suggestion labels for the customer field. Two customers with the same name
 * get their code added, so each label is unique and the right one is picked.
 */
function customerOptions(customers: Customer[]) {
  const counts = new Map<string, number>()
  for (const customer of customers) {
    const name = customer.name.toLowerCase()
    counts.set(name, (counts.get(name) ?? 0) + 1)
  }
  return customers.map((customer) => ({
    value:
      (counts.get(customer.name.toLowerCase()) ?? 0) > 1
        ? `${customer.name} (${customer.code})`
        : customer.name,
    customer,
  }))
}
