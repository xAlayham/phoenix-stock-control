import type { ItemWithStock, Unit } from '../api/items'

export const KG: Unit = { id: 1, code: 'KG', name_ar: 'كيلوغرام', name_en: 'Kilogram' }
export const PCS: Unit = { id: 2, code: 'PCS', name_ar: 'حبة', name_en: 'Piece' }
export const UNITS = [KG, PCS]

export function item(overrides: Partial<ItemWithStock> = {}): ItemWithStock {
  return {
    id: 1,
    code: 1,
    name_ar: 'فول',
    name_en: 'Fava beans',
    unit: KG,
    min_stock_level: '200.000',
    is_active: true,
    created_at: '2026-11-07T10:00:00Z',
    updated_at: '2026-11-07T10:00:00Z',
    stock_quantity: '1600.000',
    average_cost: '5.3641',
    is_low_stock: false,
    ...overrides,
  }
}
