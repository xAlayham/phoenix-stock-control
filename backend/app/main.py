from fastapi import Depends, FastAPI
from sqlalchemy import text

from app.api import audit, auth, customers, delivery_notes, items, stock, units
from app.api.deps import SessionDep, current_user
from app.api.errors import register_error_handlers

app = FastAPI(title="Phoenix Stock Control")
register_error_handlers(app)
app.include_router(auth.router)

# Everything else needs a logged-in user. Endpoints that change data also
# check a permission (see require() in app/api/deps.py).
_logged_in = [Depends(current_user)]
for router in (
    units.router,
    items.router,
    stock.router,
    customers.router,
    delivery_notes.router,
    audit.router,
):
    app.include_router(router, dependencies=_logged_in)


@app.get("/health")
def health(session: SessionDep) -> dict[str, str]:
    """Liveness check that also proves the database is reachable. No login needed."""
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
