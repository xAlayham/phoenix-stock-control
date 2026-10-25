# Phoenix Arabia Stock Control — Project Brief

This file is the handoff from a planning chat. Read it fully before helping.

## How to work with me (Frazen / Alayham)

**Goal of the collaboration: learn to build software with AI the way a professional team does.** I write the tests, Claude writes the code to pass them (test-driven development), and I review, understand and change that code where needed.

Working agreement:
- **I write the tests. Claude writes the implementation** to make them pass. Writing tests first means I design the interface (names, inputs, outputs). If I'm stuck, Claude suggests an interface and I decide.
- **Claude may write setup code without tests:** Docker, CI, database/test fixtures, config, migrations scaffolding. I review it like any other change.
- **Never write code that only satisfies the tests** (hardcoded values, special-casing test inputs). Implement the real behaviour, and point out cases my tests don't cover.
- **Nothing is merged until I can explain every line.** In PRs, explain non-obvious code in the PR description, not in a lecture. Answer my review comments and fix what I request.
- **The hard tests are mine.** For the concurrency test (no overselling under parallel confirms) and similar, teach me the technique; I write the test.
- **Don't write tests for me** unless I explicitly ask. If a ticket has no tests yet, say so and wait.

Workflow (like a real team):
- Repo: https://github.com/xAlayham/phoenix-stock-control (private). `main` only changes through pull requests.
- **One ticket = one GitHub issue** with acceptance criteria, one branch, one small PR (reviewable in ~20 minutes).
- Loop: agree the ticket → I push failing tests on the branch → Claude implements by editing files locally → I review, commit, push and open the PR → CI green → I merge.
- **I do all git and GitHub actions myself.** Claude never runs `git commit`, `git push`, or creates issues, PRs, branches or comments on GitHub. Claude may run read-only git commands (`status`, `diff`, `log`) and may draft ticket or PR text for me to post.
- **No AI attribution anywhere:** no `Co-Authored-By`, no "Generated with Claude Code", no mention of AI in code, comments, commit messages, PR or issue text.
- CI (GitHub Actions) runs the full test suite on every PR.

How to explain things:
- Explain every new term in plain words the first time it appears. Don't assume design or database vocabulary.
- When a ticket needs a concept I don't know yet (Postgres locking, Alembic, job queues, k6), give a short lesson first: concept, generic example (not this project's code), then the ticket.
- Keep explanations concise. No deadline pressure.
- Don't just agree with my ideas. Push back and argue for the best outcome.
- I'm a 2nd-year CS student (Univ. of Aberdeen). I already know Python, FastAPI, SQLAlchemy, JWT auth, pytest, GitHub Actions, Docker, React + TypeScript. New for this project: PostgreSQL, Alembic, concurrency control, job queues, k6.

## Goal

1. A real, production web app my dad's business uses daily.
2. A portfolio project with a **genuinely complex backend**, not CRUD, with measured results for my CV (e.g. "zero overselling across 500 concurrent delivery confirmations", queue throughput from k6, report latency on 1M ledger rows, real daily usage).

## The client

- **Phoenix Arabia (فينيكس أرابيا)**, Al Khobar, Saudi Arabia. Trades food goods (e.g. beans/فول, chickpeas, lentils, cumin, coriander, black seed, anise, freekeh).
- Users: **2 people (my dad and his partner), both admins with full access.** Design roles properly anyway, so more users can be added later.
- Client pays hosting. Agreed: if it breaks during my exams, it won't be fixed immediately.

## Requirements (from the client's requirements sheet: `docs/requirements.jpeg`)

**Inventory**
- Add/edit/deactivate items: item code, description (Arabic + English), unit of measure (e.g. KG, PCS, MTR, SET).
- Enter opening stock; record stock received; view current quantities.
- Auto-deduct delivered quantities. Track all movements (stock in / stock out).
- Minimum stock level per item → low-stock alert **shown in the app only (for now): row highlighted red plus an indicator/badge**.

**Customers**
- Unlimited customers: name, unique code, address, contact person, phone, email.
- Edit, search, deactivate. Delivery history per customer.
- When making a delivery, either pick an existing customer or type a new name (→ create the customer).

**Delivery notes**
- Pick customer, add one or more items with quantities, verify stock is available.
- **Automatic sequential delivery note numbers with no gaps** (confirmed).
- On confirmation, deduct stock automatically. **Stock can never go negative** (confirmed).
- Generate/print a PDF on the company's existing template (see below). Retrieve past notes.
- Cancel/amend: **admins only**, with automatic stock correction.

**Reports / dashboard**
- Dashboard: key stock info + recent transactions.
- Current balance report, stock in/out report, delivery notes by customer and by date, per-item movement history, low-stock report.
- Search/filter; export to Excel and PDF.

**Security / tech**
- Username + password login, role-based access, activity log of user actions and changes.
- Secure DB, regular backups, HTTPS.
- Web app, responsive (desktop, tablet, phone).
- Interface in **Arabic and English** (RTL support needed).
- Expandable later (e.g. multiple warehouses, invoicing). **Not an ERP or accounting system.**

**Workflow:** register items & customers → enter opening stock / receive stock → select customer & prepare delivery note → confirm delivery & deduct stock → generate PDF & update reports.

## The delivery note PDF (`docs/Delivery Note.pdf`)

A bilingual (Arabic/English) template with the Phoenix Arabia logo. The app fills in:
- Delivery Date (تاريخ التوريد), Delivery Note No. (رقم سند التسليم), PO Number (رقم طلب الشراء), Client Name (إسم العميل), Delivery Location (مكان التسليم)
- Line table: Sr. No (متسلسل), Item (إسم الصنف), QTY (الكمية), Unit (الوحدة)

Left blank and completed by hand: Received by, Date, Signature, Stamp.

Notes:
- "Sr. No / متسلسل" is the **item's serial number** (confirmed by client). In `stocks.xls` the same column numbers each item 1–12, so it's treated as a fixed per-item number (item code), not a line number.
- **Maximum 8 items per delivery note** (confirmed). Enforce it in validation.
- **No prices printed on the delivery note PDF.** Prices are stored in the app only (see Costs & revenue).
- Arabic text in PDFs needs correct shaping and RTL rendering. Two options to evaluate: overlay text onto the original PDF at fixed coordinates (keeps exact branding), or rebuild the template in HTML/CSS and render it with WeasyPrint.

## Costs & revenue (confirmed: client wants to see costs and revenue)

- **Sale price is not fixed per item.** It's agreed per customer, and the user enters the unit sale price on each delivery note line (optionally prefilled from the last price for that customer + item).
- **Cost is entered by the user** as the unit purchase cost on each stock receipt.
- **VAT is ignored entirely.**
- Reports the client wants: **profit per order (delivery note) and per month**, plus revenue / cost / profit by item and customer.
- **Purchases:** the user records a purchase (item, quantity, unit price). The app calculates the total cost and updates stock.
- **Costing method decided: weighted average cost.** No FIFO, no per-batch costing, no after-the-fact cost adjustments for now. Keep the UI simple; the averaging happens in the backend.
- The cost is captured on the ledger entry at the moment of delivery, so historical profit never changes when later stock arrives at a different price.
- Money: `NUMERIC`/`Decimal`, never float. Currency SAR.
- Cancelling a delivery note reverses revenue and COGS through compensating entries.
- Still **not accounting**: no invoices, payments, receivables or VAT filing.

## Example data (`docs/stocks.xls`, Arabic): reference only, NOT imported

Sheet "08-10-2026", title "موجودات المستودع - إدخال يوم 08-10-2026" (warehouse stock, entry of 8 Oct 2026).
Columns: متسلسل (no.) | الصنف (item) | الكمية بالمستودع (qty in warehouse) | الوحدة (unit) | إسم العميل (client) | الكمية المسحوبة (qty withdrawn) | تاريخ التوريد (delivery date) | الكمية المتبقية (remaining).
Currently 12 items, all in kg. **Old stock is ignored:** the client will enter items, costs and sales themselves once the app is finished. Use this file only as realistic sample/seed data for development.

## Open questions for the client

Resolved: no batch numbers or expiry dates for now; max 8 items per note; Sr. No = item serial number; prices agreed per customer and entered per delivery; costs entered by user on receipt; VAT ignored; no data import.

- Delivery note numbering: start from 1 or continue from an existing number? Any format (e.g. `DN-2026-0001`)?
- Is the PO number always required?
- Partial deliveries: can one PO be delivered across several notes?

## Architecture (the non-CRUD core)

Stack: **FastAPI, SQLAlchemy 2.x, PostgreSQL, Alembic, pytest, React + TypeScript (Vite), Docker, GitHub Actions.** Postgres, not SQLite: real row locks and `SELECT … FOR UPDATE SKIP LOCKED` are needed.

| Requirement | Engineering |
|---|---|
| Track all movements, auto-deduct | **Append-only stock ledger.** Balances derive from movements and are never edited in place. Optionally a cached balance row updated in the same transaction. |
| Never negative, verify availability | **Concurrency control.** Check + deduct in one transaction with row locks (lock items in a consistent order to avoid deadlocks), plus a DB `CHECK` constraint as a backstop. Prove it with a concurrency test. |
| Gapless delivery note numbers | Counter row locked inside the confirming transaction (not a Postgres SEQUENCE, which can leave gaps). Number assigned only on confirm. |
| Cancel / amend | **State machine** (draft → confirmed → cancelled). Amend = cancel + new note, or a versioned amendment. Corrections are **compensating ledger entries**, never deletes. |
| Phones / double taps | **Idempotency keys** on confirm, so a retry never deducts twice. |
| PDFs, exports, (later) alerts | **Own job queue** in Postgres: retries with backoff, idempotent handlers, dead-letter queue. Load test with k6. |
| Roles, activity log | Permission-based RBAC (roles → permissions) plus an **audit log** with actor, action, before/after. |
| Movement history, reports by date | **Point-in-time balance queries**, indexes, periodic snapshots. Benchmark on ~1M generated ledger rows. |
| Backups, HTTPS | Automated Postgres backups **with a tested restore**, HTTPS via host, CI, monitoring. |
| Arabic + English | i18n in the frontend, RTL layout, bilingual item names. |

## Phases

1. **Design.** Ledger design (done). Remaining design (tables, state diagram, permissions) is decided per ticket.
2. **Core domain.** Postgres + Alembic setup; items, units, customers; stock ledger (opening stock, receipts); derived balances; seed script with sample data.
3. **Delivery notes.** State machine, atomic confirm with locking, gapless numbering, idempotency, cancellation via reversal entries, concurrency tests.
4. **Auth, RBAC, audit log.** Then **deploy a first usable version** (basic frontend, synchronous PDF) and get the client using it.
5. **Job queue.** Build it, move PDF generation and exports onto it, k6 load test.
6. **Reports & dashboard.** Point-in-time queries, Excel/PDF exports, low-stock highlighting, performance on large data.
7. **Hardening.** Backups and restore drill, monitoring, docs, short training for the 2 users.

Build the frontend in thin slices alongside each phase.

## Status

- Day 01 (ledger design) done: [docs/design/ledger.md](docs/design/ledger.md), including the cumin worked example that becomes the first ledger test.
- Day 02 (table design) was not completed as a document. Table design is now decided ticket by ticket; the Day 02 reference tables (units, items, customers, stock_receipts, delivery_notes, delivery_note_lines with line_no 1–8, stock_ledger_entries, item_balances, users) are the starting point.

## Next step

Ticket 1: project skeleton (Claude writes, I review): FastAPI app, Postgres in Docker Compose, Alembic, pytest against a real test database, GitHub Actions CI. No features. Then ticket 2 (items and units) and ticket 3 (stock ledger), with my tests first.
