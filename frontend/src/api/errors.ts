import type { TFunction } from 'i18next'

import { ApiError, NetworkError } from './client'

/**
 * Turn any failed request into a translated message. Known backend codes have
 * their own text under errors.codes.*; anything else gets a generic message.
 */
export function errorMessage(t: TFunction, error: unknown): string {
  if (error instanceof NetworkError) return t('errors.network')
  if (error instanceof ApiError) {
    return t(`errors.codes.${error.code}`, { defaultValue: t('errors.unknown') })
  }
  return t('errors.unknown')
}

/** Errors that belong to one form field, e.g. a taken code belongs under "code". */
const FIELD_OF_CODE: Record<string, string> = {
  item_code_taken: 'code',
  unit_not_found: 'unit_id',
  insufficient_stock: 'quantity',
  unit_cost_required: 'unit_cost',
  date_in_future: 'occurred_on',
  customer_ambiguous: 'customer',
  customer_inactive: 'customer',
  customer_not_found: 'customer',
}

/**
 * Field-level messages for a form, from a validation error or a code that
 * belongs to one field. Returns an empty object if the error isn't about fields.
 */
export function fieldErrors(t: TFunction, error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {}
  if (error.code in FIELD_OF_CODE) {
    return { [FIELD_OF_CODE[error.code]]: errorMessage(t, error) }
  }
  if (error.code !== 'validation_error') return {}
  const errors: Record<string, string> = {}
  for (const field of error.fields) {
    errors[field.field] = t(`errors.fields.${field.code}`, {
      defaultValue: t('errors.fields.invalid'),
    })
  }
  return errors
}
