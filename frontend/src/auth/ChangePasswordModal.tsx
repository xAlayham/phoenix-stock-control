import { Button, Group, Modal, PasswordInput, Stack, Text } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useMutation } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { changePassword } from '../api/auth'
import { ApiError } from '../api/client'
import { errorMessage } from '../api/errors'

export const MIN_PASSWORD_LENGTH = 10 // same rule as the backend

export function ChangePasswordModal({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const form = useForm({
    initialValues: { current: '', next: '', repeat: '' },
    validate: {
      current: (value) => (value ? null : t('validation.required')),
      next: (value) =>
        value.length >= MIN_PASSWORD_LENGTH
          ? null
          : t('password.tooShort', { count: MIN_PASSWORD_LENGTH }),
      repeat: (value, values) => (value === values.next ? null : t('password.noMatch')),
    },
  })

  const save = useMutation({
    mutationFn: (values: typeof form.values) => changePassword(values.current, values.next),
    onSuccess: () => {
      notifications.show({ color: 'green', message: t('password.changed') })
      onClose()
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'wrong_password') {
        form.setFieldError('current', t('password.wrong'))
      } else {
        notifications.show({ color: 'red', message: errorMessage(t, error) })
      }
    },
  })

  return (
    <Modal opened onClose={onClose} title={t('password.title')}>
      <form onSubmit={form.onSubmit((values) => save.mutate(values))} noValidate>
        <Stack>
          <Text size="sm">{t('password.body')}</Text>
          <PasswordInput
            label={t('password.current')}
            autoComplete="current-password"
            data-autofocus
            {...form.getInputProps('current')}
          />
          <PasswordInput
            label={t('password.new')}
            autoComplete="new-password"
            {...form.getInputProps('next')}
          />
          <PasswordInput
            label={t('password.repeat')}
            autoComplete="new-password"
            {...form.getInputProps('repeat')}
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
