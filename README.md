# Phoenix Arabia Stock Control

Stock control web app for Phoenix Arabia: items, customers, stock ledger, delivery notes, reports.

## Run locally

Needs Docker and Python 3.12.

```bash
# Start Postgres (dev database "phoenix" and test database "phoenix_test", on port 5433)
docker compose up -d

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

alembic upgrade head          # apply migrations to the dev database
python -m app.seed            # optional: sample items, stock and customers
uvicorn app.main:app --reload # http://localhost:8000/docs
```

`python -m app.seed --reset` wipes items, stock and customers and seeds again. It refuses to run when `ENVIRONMENT=production`.

## Frontend

Needs Node 24. Run the backend first (above), then:

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

The dev server forwards `/api/...` to the backend on port 8000.

```bash
npm test                      # unit and component tests
npm run lint && npm run typecheck
```

## Tests and lint

```bash
cd backend
pytest
ruff check . && ruff format --check .
```

Tests run against `phoenix_test`. Each test runs in a transaction that is rolled back, so tests never see each other's data.

## Migrations

```bash
cd backend
alembic revision --autogenerate -m "add items"   # after changing models
alembic upgrade head
alembic downgrade -1
```

## How we work

Every change goes through a pull request: one ticket (GitHub issue), one branch, one PR. Tests are written first; CI must pass before merging.
