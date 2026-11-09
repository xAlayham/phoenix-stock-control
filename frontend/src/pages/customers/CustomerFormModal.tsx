import { Button, Group, Modal, Stack, TextInput, Textarea } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import {
  type Customer,
  type CustomerInput,
  createCustomer,
  updateCustomer,
} from '../../api/customers'
import { errorMessage, fieldErrors } from '../../api/errors'

interface Props {
  /** The customer to edit, or null to create a new one. */
  customer: Customer | null
  onClose: () => void
}

export function CustomerFormModal({ customer, onClose }: Props) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const isNew = customer === null

  const form = useForm<CustomerInput>({
    initialValues: {
      name: customer?.name ?? '',
      address: customer?.address ?? '',
      contact_person: customer?.contact_person ?? '',
      phone: customer?.phone ?? '',
      email: customer?.email ?? '',
    },
    // Only the name is checked here; phone and email formats are the backend's call.
    validate: { name: (value) => (value.trim() ? null : t('validation.required')) },
  })

  const save = useMutation({
    // Empty optional fields are sent as "", which the API stores as empty (null).
    // When editing, that is also how a phone or email is cleared.
    mutationFn: (values: CustomerInput) =>
      isNew ? createCustomer(values) : updateCustomer(customer.id, values),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ['customers'] })
      notifications.show({
        color: 'green',
        message: t(isNew ? 'customers.created' : 'customers.updated', { code: saved.code }),
      })
      onClose()
    },
    onError: (error) => {
      const errors = fieldErrors(t, error)
      // The backend's generic field messages, made specific where we know better.
      if (errors.phone) errors.phone = t('customers.invalidPhone')
      if (errors.email) errors.email = t('customers.invalidEmail')
      if (Object.keys(errors).length > 0) form.setErrors(errors)
      else notifications.show({ color: 'red', message: errorMessage(t, error) })
    },
  })

  return (
    <Modal
      opened
      onClose={onClose}
      title={isNew ? t('customers.new') : t('customers.editTitle', { code: customer.code })}
    >
      <form onSubmit={form.onSubmit((values) => save.mutate(values))} noValidate>
        <Stack>
          {/* dir="auto": a name can be Arabic or English, so follow what's typed */}
          <TextInput
            label={t('customers.fields.name')}
            dir="auto"
            required
            data-autofocus
            {...form.getInputProps('name')}
          />
          <TextInput
            label={`${t('customers.fields.contact')} (${t('common.optional')})`}
            dir="auto"
            {...form.getInputProps('contact_person')}
          />
          <TextInput
            label={`${t('customers.fields.phone')} (${t('common.optional')})`}
            type="tel"
            dir="ltr"
            {...form.getInputProps('phone')}
          />
          <TextInput
            label={`${t('customers.fields.email')} (${t('common.optional')})`}
            type="email"
            dir="ltr"
            {...form.getInputProps('email')}
          />
          <Textarea
            label={`${t('customers.fields.address')} (${t('common.optional')})`}
            dir="auto"
            autosize
            minRows={2}
            {...form.getInputProps('address')}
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
