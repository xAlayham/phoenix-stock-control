import { Button, Group, Modal, Stack, Text, Textarea } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useTranslation } from 'react-i18next'

interface Props {
  number: number | null
  loading: boolean
  onCancelNote: (reason: string) => void
  onClose: () => void
}

/** Asks for the reason before cancelling a confirmed delivery note. */
export function CancelNoteModal({ number, loading, onCancelNote, onClose }: Props) {
  const { t } = useTranslation()
  const form = useForm({
    initialValues: { reason: '' },
    validate: { reason: (value) => (value.trim() ? null : t('validation.required')) },
  })

  return (
    <Modal opened onClose={onClose} title={t('deliveryNotes.page.cancelDialog.title', { number })}>
      <form onSubmit={form.onSubmit(({ reason }) => onCancelNote(reason.trim()))} noValidate>
        <Stack>
          <Text size="sm">{t('deliveryNotes.page.cancelDialog.body')}</Text>
          <Textarea
            label={t('deliveryNotes.page.details.reason')}
            required
            autosize
            minRows={2}
            data-autofocus
            {...form.getInputProps('reason')}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t('deliveryNotes.page.cancelDialog.keep')}
            </Button>
            <Button type="submit" color="red" loading={loading}>
              {t('deliveryNotes.page.actions.cancel')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
