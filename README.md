# Phoenix Arabia Stock Control

Stock control for a food-trading business in Saudi Arabia: stock, customers, delivery notes and profit, in Arabic and English, on desktop and phone. In active development, going live soon.

## Features

- **Append-only stock ledger** with weighted average cost; past profit never changes.
- **No overselling** under concurrent confirmations, using row locks, proven by tests.
- **Gapless delivery note numbers** from a locked counter, not a sequence.
- **Idempotent confirm and cancel**, so a double tap never deducts twice.
- **Arabic PDFs** printed onto the company's own template.
- **Login, permissions and an append-only activity log.**

## Screenshots

![Items with low-stock alerts](docs/screenshots/items-en.png)

![A confirmed delivery note in Arabic, with cost and profit](docs/screenshots/note-ar.png)

<img src="docs/screenshots/customer-ar-phone.png" alt="A customer's page on a phone" width="300">

## Delivery note PDF

Confirmed notes print onto the company's own bilingual template: the app draws only the filled-in text (Arabic shaped and right to left, long names shrunk to fit) and lays it over the original PDF, so the branding stays exact. No prices are printed. The template itself isn't in this repository; below, a sample note is printed onto a plain stand-in form with the same layout.

![A sample delivery note printed onto a stand-in form](docs/screenshots/delivery-note-pdf.png)

## Stack

FastAPI, SQLAlchemy, PostgreSQL, Alembic, React, TypeScript, Mantine, WeasyPrint, Docker, GitHub Actions. About 640 tests (pytest, Vitest).

## How to run

Needs Docker, Python 3.12 and Node 24.

```bash
docker compose up -d

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and log in as `admin` / `phoenix-dev-password`.

Tests: `pytest` in `backend`, `npm test` in `frontend`. Printing needs the company's template PDF at `docs/Delivery Note.pdf` (or set `DELIVERY_NOTE_TEMPLATE`).
