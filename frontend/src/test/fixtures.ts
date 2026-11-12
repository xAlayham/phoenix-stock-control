import type { CurrentUser } from '../api/auth'
import type { Customer } from '../api/customers'
import type { DeliveryNote, DeliveryNoteLine, DeliveryNoteSummary } from '../api/deliveryNotes'
import type { ItemWithStock, Unit } from '../api/items'
import type { Movement } from '../api/stock'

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
    stock_value: '8582.56',
    average_cost: '5.3641',
    is_low_stock: false,
    ...overrides,
  }
}

export function movement(overrides: Partial<Movement> = {}): Movement {
  return {
    id: 1,
    item_id: 1,
    entry_type: 'receipt',
    quantity: '500.000',
    unit_cost: '5.6000',
    value: '2800.0000000',
    occurred_on: '2026-09-28',
    recorded_at: '2026-11-07T10:00:00Z',
    note: null,
    balance_quantity: '1350.000',
    balance_value: '7220.00',
    balance_average_cost: '5.3481',
    ...overrides,
  }
}

export function customer(overrides: Partial<Customer> = {}): Customer {
  return {
    id: 1,
    code: 1,
    name: 'Al Noor Trading',
    address: 'Prince Turki St, Al Khobar',
    contact_person: 'Ahmed',
    phone: '+966 55 444 7788',
    email: 'orders@alnoor.example',
    is_active: true,
    created_at: '2026-11-07T10:00:00Z',
    updated_at: '2026-11-07T10:00:00Z',
    ...overrides,
  }
}

export function noteSummary(overrides: Partial<DeliveryNoteSummary> = {}): DeliveryNoteSummary {
  return {
    id: 1,
    number: 1,
    status: 'confirmed',
    customer: { id: 1, code: 1, name: 'Al Noor Trading' },
    customer_name: 'Al Noor Trading',
    po_number: 'PO-1001',
    delivery_date: '2026-11-07',
    line_count: 2,
    total: '1365.00',
    ...overrides,
  }
}

export function noteLine(overrides: Partial<DeliveryNoteLine> = {}): DeliveryNoteLine {
  return {
    line_no: 1,
    item: { id: 1, code: 1, name_ar: 'فول', name_en: 'Fava beans', unit: KG },
    quantity: '150.000',
    unit_price: '7.0000',
    line_total: '1050.00',
    cost: null,
    profit: null,
    ...overrides,
  }
}

/** A full delivery note; a draft unless overridden. */
export function deliveryNote(overrides: Partial<DeliveryNote> = {}): DeliveryNote {
  return {
    id: 7,
    number: null,
    status: 'draft',
    customer: { id: 1, code: 1, name: 'Al Noor Trading' },
    customer_name: 'Al Noor Trading',
    confirmed_at: null,
    cancelled_at: null,
    cancellation_reason: null,
    po_number: 'PO-77',
    delivery_date: '2026-11-08',
    delivery_location: 'Warehouse 4, Dammam',
    lines: [noteLine()],
    total: '1050.00',
    total_cost: null,
    profit: null,
    created_at: '2026-11-08T10:00:00Z',
    updated_at: '2026-11-08T10:00:00Z',
    ...overrides,
  }
}

export const ALL_PERMISSIONS = [
  'audit_log.view',
  'customers.manage',
  'delivery_notes.cancel',
  'delivery_notes.confirm',
  'delivery_notes.edit',
  'items.manage',
  'stock.adjust',
  'stock.receive',
  'units.manage',
]

/** The logged-in user: an admin, unless overridden. */
export function me(overrides: Partial<CurrentUser> = {}): CurrentUser {
  return {
    id: 1,
    username: 'admin',
    display_name: 'Abu Khalid',
    role: 'admin',
    permissions: ALL_PERMISSIONS,
    ...overrides,
  }
}
