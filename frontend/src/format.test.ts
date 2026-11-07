import { describe, expect, it } from 'vitest'

import { formatCost, formatMoney, formatQuantity } from './format'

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
