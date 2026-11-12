import { describe, expect, it } from 'vitest'

import {
  businessTodayIso,
  formatCost,
  formatDate,
  formatDateTime,
  formatMoney,
  formatQuantity,
} from './format'

describe('number formatting', () => {
  it.each([
    ['1600.000', '1,600'],
    ['137.650', '137.65'],
    ['0.001', '0.001'],
    ['0.000', '0'],
    ['-2.350', '-2.35'],
  ])('quantity %s → %s', (value, expected) => {
    expect(formatQuantity(value)).toBe(expected)
  })

  it.each([
    ['2200', '2,200.00'],
    ['41.1495885', '41.15'],
  ])('money %s → %s', (value, expected) => {
    expect(formatMoney(value)).toBe(expected)
  })

  it.each([
    ['4.7500', '4.75'],
    ['4.8889', '4.8889'],
    ['18.6667', '18.6667'],
    [null, '—'],
  ])('cost %s → %s', (value, expected) => {
    expect(formatCost(value)).toBe(expected)
  })

  it('always uses western digits', () => {
    expect(formatQuantity('1234567.5')).toMatch(/^[0-9,.]+$/)
  })
})

describe('date formatting', () => {
  it('shows a date-only value in English', () => {
    expect(formatDate('2026-11-07', 'en')).toBe('07 Nov 2026')
  })

  it('shows Arabic month names with western digits', () => {
    expect(formatDate('2026-11-07', 'ar')).toBe('07 نوفمبر 2026')
  })

  it('never shifts the day, whatever the timezone', () => {
    expect(formatDate('2026-01-01', 'en')).toBe('01 Jan 2026')
  })
})

describe("today's date", () => {
  it('is the date in Riyadh, not on the device', () => {
    // 22:30 UTC on 1 March is already 01:30 on 2 March in Riyadh (UTC+3)
    expect(businessTodayIso(new Date('2026-03-01T22:30:00Z'))).toBe('2026-03-02')
  })

  it('is the same day when both agree', () => {
    expect(businessTodayIso(new Date('2026-03-01T12:00:00Z'))).toBe('2026-03-01')
  })

  it('is just before midnight in Riyadh', () => {
    expect(businessTodayIso(new Date('2026-03-01T20:59:59Z'))).toBe('2026-03-01')
  })
})

describe('formatDateTime', () => {
  it('shows a moment in Riyadh time, whatever the device timezone', () => {
    expect(formatDateTime('2026-11-09T21:30:00Z', 'en')).toBe('10 Nov 2026, 00:30')
  })

  it('uses western digits in Arabic', () => {
    expect(formatDateTime('2026-11-09T21:30:00Z', 'ar')).toMatch(/^10 .* 2026.*00:30$/)
  })
})
