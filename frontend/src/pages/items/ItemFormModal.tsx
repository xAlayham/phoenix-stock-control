import { Button, Group, Modal, NumberInput, Select, Stack, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { errorMessage, fieldErrors } from '../../api/errors'
import { type Item, createItem, listUnits, updateItem } from '../../api/items'

interface Props {
  /** The item to edit, or null to create a new one. */
  item: Item | null
  opened: boolean
  onClose: () => void
}

interface Values {
  code: number | string
  name_ar: string
  name_en: string
  unit_id: string | null // Select works with string values
  min_stock_level: number | string
}

function initialValues(item: Item | null): Values {
  return {
    code: item?.code ?? '',
    name_ar: item?.name_ar ?? '',
    name_en: item?.name_en ?? '',
    unit_id: item ? String(item.unit.id) : null,
    min_stock_level: item ? Number(item.min_stock_level) : 0,
  }
}

export function ItemFormModal({ item, opened, onClose }: Props) {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const units = useQuery({ queryKey: ['units'], queryFn: listUnits })
  const isNew = item === null

  const form = useForm<Values>({
    initialValues: initialValues(item),
    validate: {
      code: (value) =>
        isNew && !(Number.isInteger(Number(value)) && Number(value) > 0 && value !== '')
          ? t('validation.positiveWholeNumber')
          : null,
      name_ar: (value) => (value.trim() ? null : t('validation.required')),
      name_en: (value) => (value.trim() ? null : t('validation.required')),
      unit_id: (value) => (value ? null : t('validation.required')),
      min_stock_level: (value) =>
        value === '' ? t('validation.required') : Number(value) < 0 ? t('validation.notNegative') : null,
    },
  })

  const save = useMutation({
    mutationFn: (values: Values) => {
      const fields = {
        name_ar: values.name_ar.trim(),
        name_en: values.name_en.trim(),
        unit_id: Number(values.unit_id),
        // Sent as a string so the decimal reaches the API exactly as typed.
        min_stock_level: String(values.min_stock_level),
      }
      return isNew
        ? createItem({ code: Number(values.code), ...fields })
        : updateItem(item.id, fields)
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['items'] })
      notifications.show({
        color: 'green',
        message: t(isNew ? 'items.created' : 'items.updated', { code: saved.code }),
      })
      onClose()
    },
    onError: (error) => {
      const errors = fieldErrors(t, error)
      if (Object.keys(errors).length > 0) form.setErrors(errors)
      else notifications.show({ color: 'red', message: errorMessage(t, error) })
    },
  })

  const unitOptions = (units.data ?? []).map((unit) => ({
    value: String(unit.id),
    label: `${unit.code} — ${i18n.language === 'ar' ? unit.name_ar : unit.name_en}`,
  }))

  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title={isNew ? t('items.new') : t('items.editTitle', { code: item.code })}
    >
      <form onSubmit={form.onSubmit((values) => save.mutate(values))} noValidate>
        <Stack>
          <NumberInput
            label={t('items.fields.code')}
            description={t('items.fields.codeHint')}
            disabled={!isNew}
            allowDecimal={false}
            allowNegative={false}
            required={isNew}
            {...form.getInputProps('code')}
          />
          <TextInput
            label={t('items.fields.nameAr')}
            dir="rtl"
            required
            {...form.getInputProps('name_ar')}
          />
          <TextInput
            label={t('items.fields.nameEn')}
            dir="ltr"
            required
            {...form.getInputProps('name_en')}
          />
          <Select
            label={t('items.fields.unit')}
            data={unitOptions}
            required
            {...form.getInputProps('unit_id')}
          />
          <NumberInput
            label={t('items.fields.minStockLevel')}
            description={t('items.fields.minStockLevelHint')}
            decimalScale={3}
            allowNegative={false}
            min={0}
            required
            {...form.getInputProps('min_stock_level')}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={save.isPending}>
              {t('common.save')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
