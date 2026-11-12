/**
 * Number formatting for display. Always western digits (0-9) with comma
 * grouping, in English and Arabic alike, as is usual in Saudi business software.
 *
 * The API sends decimals as strings ("1600.000") so no precision is lost in
 * transit. Converting to a JS number here is for display only: values are
 * never calculated with or sent back from these.
 */

const formatters = new Map<string, Intl.NumberFormat>()

function format(value: string, minDecimals: number, maxDecimals: number): string {
  const key = `${minDecimals}-${maxDecimals}`
  let formatter = formatters.get(key)
  if (!formatter) {
    formatter = new Intl.NumberFormat('en-US', {
      minimumFractionDigits: minDecimals,
      maximumFractionDigits: maxDecimals,
    })
    formatters.set(key, formatter)
  }
  return formatter.format(Number(value))
}

/** Quantities: up to 3 decimals, no trailing zeros. "1600.000" → "1,600". */
export function formatQuantity(value: string): string {
  return format(value, 0, 3)
}

/** SAR amounts: always 2 decimals. "2200" → "2,200.00". */
export function formatMoney(value: string): string {
  return format(value, 2, 2)
}

/** Cost per unit: 2 to 4 decimals. "4.7500" → "4.75", "4.8889" → "4.8889". None → "—". */
export function formatCost(value: string | null): string {
  return value === null ? '—' : format(value, 2, 4)
}

const dateFormatters = new Map<string, Intl.DateTimeFormat>()

/**
 * A date-only string ("2026-11-07") as "07 Nov 2026", or "07 نوفمبر 2026" in
 * Arabic, always with western digits and the Gregorian calendar.
 */
export function formatDate(value: string, language: string): string {
  const locale = language === 'ar' ? 'ar-SA-u-nu-latn-ca-gregory' : 'en-GB'
  let formatter = dateFormatters.get(locale)
  if (!formatter) {
    // timeZone UTC: the string has no time, so read and print it as midnight UTC,
    // otherwise a browser west of UTC would show the day before.
    formatter = new Intl.DateTimeFormat(locale, {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      timeZone: 'UTC',
    })
    dateFormatters.set(locale, formatter)
  }
  return formatter.format(new Date(`${value}T00:00:00Z`))
}

/** The business runs on Riyadh time; the backend uses the same timezone. */
export const BUSINESS_TIMEZONE = 'Asia/Riyadh'

const businessDateParts = new Intl.DateTimeFormat('en-US', {
  timeZone: BUSINESS_TIMEZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

/**
 * Today's date in Riyadh as "YYYY-MM-DD", whatever timezone the device is in.
 * Matches the backend's idea of "today", so a date it accepts is never refused.
 */
export function businessTodayIso(now: Date = new Date()): string {
  const parts = Object.fromEntries(
    businessDateParts.formatToParts(now).map((part) => [part.type, part.value]),
  )
  return `${parts.year}-${parts.month}-${parts.day}`
}

const dateTimeFormatters = new Map<string, Intl.DateTimeFormat>()

/** A moment ("2026-11-09T21:30:00Z") as Riyadh date and time: "10 Nov 2026, 00:30". */
export function formatDateTime(value: string, language: string): string {
  const locale = language === 'ar' ? 'ar-SA-u-nu-latn-ca-gregory' : 'en-GB'
  let formatter = dateTimeFormatters.get(locale)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat(locale, {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      timeZone: BUSINESS_TIMEZONE,
    })
    dateTimeFormatters.set(locale, formatter)
  }
  return formatter.format(new Date(value))
}
