import {
  Button,
  Group,
  Modal,
  NumberInput,
  SegmentedControl,
  Stack,
  Text,
  TextInput,
  Textarea,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { errorMessage, fieldErrors } from '../../api/errors'
import type { ItemWithStock } from '../../api/items'
import { recordAdjustment, recordOpeningStock, recordReceipt } from '../../api/stock'
import { businessTodayIso, formatQuantity } from '../../format'

export type MovementKind = 'opening' | 'receipt' | 'adjustment'

interface Props {
  item: ItemWithStock
  kind: MovementKind
  onClose: () => void
}

interface Values {
  direction: 'out' | 'in' // adjustments only
  quantity: number | string
  unit_cost: number | string
  occurred_on: string
  note: string
}

export function StockMovementModal({ item, kind, onClose }: Props) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const isAdjustment = kind === 'adjustment'
  // One key for this form, made when it opens and reused by every Save click in
  // it: if a save reached the server but the answer got lost, saving again
  // returns that first result instead of recording the stock twice.
  const [idempotencyKey] = useState(() => crypto.randomUUID())

  const form = useForm<Values>({
    initialValues: { direction: 'out', quantity: '', unit_cost: '', occurred_on: businessTodayIso(), note: '' },
    validate: {
      quantity: (value) =>
        value === '' ? t('validation.required') : Number(value) > 0 ? null : t('validation.positive'),
      // Required for stock in, except an adjustment, which can use the average cost.
      unit_cost: (value) => (value === '' && !isAdjustment ? t('validation.required') : null),
      occurred_on: (value) => (value ? null : t('validation.required')),
      note: (value) => (isAdjustment && !value.trim() ? t('validation.required') : null),
    },
  })
  const removing = isAdjustment && form.values.direction === 'out'

  const save = useMutation({
    mutationFn: (values: Values) => {
      // Strings, so the decimals reach the API exactly as typed.
      const quantity = String(values.quantity)
      const unitCost = values.unit_cost === '' ? undefined : String(values.unit_cost)
      const note = values.note.trim() || undefined
      const occurred_on = values.occurred_on
      if (kind === 'adjustment') {
        return recordAdjustment(item.id, {
          quantity: values.direction === 'out' ? `-${quantity}` : quantity,
          unit_cost: values.direction === 'in' ? unitCost : undefined,
          note: note ?? '',
          occurred_on,
        }, idempotencyKey)
      }
      const input = { quantity, unit_cost: unitCost ?? '', occurred_on, note }
      return kind === 'opening'
        ? recordOpeningStock(item.id, input, idempotencyKey)
        : recordReceipt(item.id, input, idempotencyKey)
    },
    onSuccess: () => {
      // Refreshes this item, its history and every items list.
      void queryClient.invalidateQueries({ queryKey: ['items'] })
      notifications.show({ color: 'green', message: t('movement.saved') })
      onClose()
    },
    onError: (error) => {
      const errors = fieldErrors(t, error)
      if (Object.keys(errors).length > 0) form.setErrors(errors)
      else notifications.show({ color: 'red', message: errorMessage(t, error) })
    },
  })

  return (
    <Modal opened onClose={onClose} title={t(`movement.titles.${kind}`)}>
      <form onSubmit={form.onSubmit((values) => save.mutate(values))} noValidate>
        <Stack>
          {kind === 'opening' && (
            <Text size="sm" c="dimmed">
              {t('movement.openingHint')}
            </Text>
          )}
          {isAdjustment && (
            <SegmentedControl
              fullWidth
              data={[
                { value: 'out', label: t('movement.direction.out') },
                { value: 'in', label: t('movement.direction.in') },
              ]}
              {...form.getInputProps('direction')}
            />
          )}
          <NumberInput
            label={t('movement.fields.quantity', { unit: item.unit.code })}
            description={
              removing
                ? t('movement.available', {
                    quantity: formatQuantity(item.stock_quantity),
                    unit: item.unit.code,
                  })
                : undefined
            }
            decimalScale={3}
            allowNegative={false}
            required
            data-autofocus
            {...form.getInputProps('quantity')}
          />
          {!removing && (
            <NumberInput
              label={t('movement.fields.unitCost')}
              description={isAdjustment ? t('movement.fields.unitCostAdjustHint') : undefined}
              decimalScale={4}
              allowNegative={false}
              required={!isAdjustment}
              {...form.getInputProps('unit_cost')}
            />
          )}
          <TextInput
            type="date"
            label={t('movement.fields.date')}
            description={t('movement.fields.dateHint')}
            max={businessTodayIso()}
            required
            {...form.getInputProps('occurred_on')}
          />
          {isAdjustment ? (
            <Textarea
              label={t('movement.fields.reason')}
              description={t('movement.fields.reasonHint')}
              required
              autosize
              minRows={2}
              {...form.getInputProps('note')}
            />
          ) : (
            <TextInput
              label={`${t('movement.fields.note')} (${t('common.optional')})`}
              {...form.getInputProps('note')}
            />
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={save.isPending} color={removing ? 'red' : undefined}>
              {t('common.save')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
