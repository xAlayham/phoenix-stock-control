stock_ledger_entries:
id: bigint identity, PK
item_id: FK to items, not null
entry_type: enum, not null, one of: opening, receipt, delivery, delivery_reversal, adjustment
quantity: NUMERIC(14, 3) not null, <> 0
unit_cost: NUMERIC(14, 4) not null
occurred_on: date, not null
recorded_at: timestamptz (date + time + timezone), not null, default now
created_by: FK to users, not null
delivery_note_line_id: FK, nullable
reverses_entry_id: FK to self, nullable, unique
note: text, nullable

1. Signed quantity. The balance is a plain SUM, with no CASE. Add a CHECK that the sign matches the type(delivery < 0, receipt > 0, etc)
2. Opening stock is its own type. It basically behaves like a receipt but reports need to tell "bought" from "started with"
3. Unit cost goes on every row. Capturing it on outbound rows is what freezes historical profit.
4. Sale price goes on the delivery note line, not the ledger. The ledeger records stock and its cost. Revenue belongs to the sale and profit is a join between the two.
5. Use real nullable FKs rather than generic source_type / source_id pair, because the database can then enforce integrity. With only two or three sources, the nullable columns are cheap.
6. Precision: 3 decimals for quantity, 4 for unit cost (averages don't divide evenly), 2 for SAR totals. Round only when producing money totals.
7. Enforcing append-only: the app's DB role gets INSERT and SELECT only on this table, with UPDATE and DELETE revoked. A trigger that raises on update or delete is a second layer.
8. Backdating: allow occurred_on in the past for reporting, but always apply cost in id order (the order things were entered). Otherwise a late entry with an old date would change the cost, and so the profit, of deliveries that were already confirmed.


Balance strategy: Keep a cached item_balances row per item from day one, with quantity and total_value, updated in the same transaction as the ledger insert. 
Store total_value and derive the average as total_value / quantity. A stored average accumulates rounding error. The ledger statys the source of turth and a rebuild check compares the two.


The gap: stock adjustments. Bulk food sold by weight has spillage, spoilage, weighing differences and stock-count corrections. Without an adjustment type, the ledger drifts from the physical warehouse and the user have no way to fix it. 


Cancellation rule:
- When a delivery is Cancelled, the stock comes back into the warehouse. This will be treated as a positive entry
- The entry type is delivery_reversal, and reverses_entry_id points at the original delivery row.
- The returned stock uses the unit_cost of the original delivery row, not today's average. Otherwise the total stock value would no longer match what was actually paid for the stock.
- The original delivery row is never edited or deleted.


Worked example (cumin, kg). This becomes the first test.

| Step | Ledger row | Qty on hand | Total value | Average cost | Profit |
|---|---|---|---|---|---|
| 1. Opening stock 200 kg at 10.00 | +200 at 10.00 | 200 | 2,000 | 10.00 | |
| 2. Delivery 50 kg, sold at 15.00 | -50 at 10.00 | 150 | 1,500 | 10.00 | 250 |
| 3. Receipt 100 kg at 13.00 | +100 at 13.00 | 250 | 2,800 | 11.20 | |
| 4. Delivery 100 kg, sold at 16.00 | -100 at 11.20 | 150 | 1,680 | 11.20 | 480 |
| 5. Cancel the step 2 delivery | +50 at 10.00 | 200 | 2,180 | 10.90 | -250 |

Check: paid 2,000 + 1,300 = 3,300. Cost of the one remaining delivery = 1,120. 3,300 - 1,120 = 2,180.
Returning at today's average (11.20) would give 2,240, which is 60 SAR of stock nobody bought.