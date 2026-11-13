# Phoenix Arabia Stock Control

Stock control web app for Phoenix Arabia: items, customers, stock ledger, delivery notes, reports.

## Run locally

Needs Docker, Python 3.12 and Pango (for PDFs; on Ubuntu `sudo apt install libpango-1.0-0 libpangoft2-1.0-0`, usually already there).

```bash
# Start Postgres (dev database "phoenix" and test database "phoenix_test", on port 5433)
docker compose up -d

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

alembic upgrade head          # apply migrations to the dev database
python -m app.seed            # optional: sample data and a dev admin (admin / phoenix-dev-password)
uvicorn app.main:app --reload # http://localhost:8000/docs
```

`python -m app.seed --reset` wipes items, stock, customers and users and seeds again. It refuses to run when `ENVIRONMENT=production`.

Every endpoint except `/health` and `/auth/login` needs a login. In `/docs`, call `POST /auth/login` first; the browser keeps the session cookie.

Users are managed from the command line (there is no sign-up page). This works in production too:

```bash
python -m app.users create ali --name "Ali"   # asks for the password; role admin by default
python -m app.users set-password ali          # also logs ali out everywhere
python -m app.users deactivate ali            # ends ali's sessions at once
python -m app.users list
```

Every change, login and failed login is recorded in the activity log (`GET /audit-log`, or Activity log in the app), which can't be edited or deleted.

### Printing delivery notes

`GET /delivery-notes/{id}/pdf` (the Print button) prints a confirmed note onto the client's own blank delivery note PDF. That file is the client's and is **not in the repository**: put it at `docs/Delivery Note.pdf` (the default), or set `DELIVERY_NOTE_TEMPLATE` to its path. The positions of the boxes are in `backend/app/pdf/delivery_note.py`; if the template's layout changes, they need measuring again. The tests print on a generated stand-in page.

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
