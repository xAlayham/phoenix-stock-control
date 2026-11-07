import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import ar from './locales/ar.json'
import en from './locales/en.json'

export const LANGUAGES = ['en', 'ar'] as const
export type Language = (typeof LANGUAGES)[number]

const STORAGE_KEY = 'language'
const DEFAULT_LANGUAGE: Language = 'en'

export function directionOf(language: Language): 'ltr' | 'rtl' {
  return language === 'ar' ? 'rtl' : 'ltr'
}

function isLanguage(value: unknown): value is Language {
  return LANGUAGES.includes(value as Language)
}

// localStorage can be unavailable (private mode, blocked storage): fall back quietly.
function storedLanguage(): Language {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return isLanguage(value) ? value : DEFAULT_LANGUAGE
  } catch {
    return DEFAULT_LANGUAGE
  }
}

/** Switch language, and set <html lang dir> so the whole page flips for Arabic. */
export async function setLanguage(language: Language): Promise<void> {
  await i18n.changeLanguage(language)
  document.documentElement.lang = language
  document.documentElement.dir = directionOf(language)
  try {
    localStorage.setItem(STORAGE_KEY, language)
  } catch {
    // Not remembered across visits; the switch still works for this visit.
  }
}

export function currentLanguage(): Language {
  return isLanguage(i18n.language) ? i18n.language : DEFAULT_LANGUAGE
}

const initialLanguage = storedLanguage()

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, ar: { translation: ar } },
  lng: initialLanguage,
  fallbackLng: DEFAULT_LANGUAGE,
  interpolation: { escapeValue: false }, // React already escapes
})

// Set before the first render, so Mantine's DirectionProvider picks it up on mount.
document.documentElement.lang = initialLanguage
document.documentElement.dir = directionOf(initialLanguage)

export default i18n
