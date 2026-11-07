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
