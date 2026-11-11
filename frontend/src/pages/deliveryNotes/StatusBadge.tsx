import { Badge } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { DeliveryNoteStatus } from '../../api/deliveryNotes'

const COLORS: Record<DeliveryNoteStatus, string> = {
  draft: 'gray',
  confirmed: 'green',
  cancelled: 'red',
}

export function StatusBadge({ status }: { status: DeliveryNoteStatus }) {
  const { t } = useTranslation()
  return (
    <Badge color={COLORS[status]} variant="light">
      {t(`deliveryNotes.statuses.${status}`)}
    </Badge>
  )
}
