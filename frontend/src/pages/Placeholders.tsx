import { Anchor, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

/** Stand-in pages until each screen is built (F2-F4). */
export function ComingSoon({ titleKey }: { titleKey: string }) {
  const { t } = useTranslation()
  return (
    <Stack>
      <Title order={2}>{t(titleKey)}</Title>
      <Text c="dimmed">{t('pages.comingSoon')}</Text>
    </Stack>
  )
}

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
