import { Button, Group, Modal, Stack, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

interface Props {
  opened: boolean
  title: string
  message: string
  confirmLabel: string
  loading?: boolean
  /** Red by default: most confirmations are for something destructive. */
  color?: string
  onConfirm: () => void
  onCancel: () => void
}

/** "Are you sure?" for actions that deserve a second look, e.g. deactivating. */
export function ConfirmModal({
  opened,
  title,
  message,
  confirmLabel,
  loading,
  color = 'red',
  onConfirm,
  onCancel,
}: Props) {
  const { t } = useTranslation()
  return (
    <Modal opened={opened} onClose={onCancel} title={title}>
      <Stack>
        <Text size="sm">{message}</Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={onCancel}>
            {t('common.cancel')}
          </Button>
          <Button color={color} loading={loading} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
