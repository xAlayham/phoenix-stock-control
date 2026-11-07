import { SegmentedControl, useDirection } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { currentLanguage, directionOf, type Language, setLanguage } from '../i18n'

export function LanguageSwitch() {
  const { t } = useTranslation()
  const { setDirection } = useDirection()

  async function change(value: string) {
    const language = value as Language
    await setLanguage(language)
    setDirection(directionOf(language))
  }

  return (
    <SegmentedControl
      aria-label={t('app.language')}
      size="xs"
      value={currentLanguage()}
      onChange={change}
      data={[
        { value: 'en', label: 'English' },
        { value: 'ar', label: 'العربية' },
      ]}
    />
  )
}
