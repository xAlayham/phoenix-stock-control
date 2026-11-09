import { Anchor, Stack, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

export function NotFound() {
  const { t } = useTranslation()
  return (
    <Stack>
      <Text>{t('pages.notFound')}</Text>
      <Anchor component={Link} to="/items">
        {t('pages.backHome')}
      </Anchor>
    </Stack>
  )
}
