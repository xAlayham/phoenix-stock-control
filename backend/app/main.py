from fastapi import FastAPI
from sqlalchemy import text

from app.api import customers, delivery_notes, items, stock, units
from app.api.deps import SessionDep
from app.api.errors import register_error_handlers

app = FastAPI(title="Phoenix Stock Control")
register_error_handlers(app)
app.include_router(units.router)
app.include_router(items.router)
app.include_router(stock.router)
app.include_router(customers.router)
app.include_router(delivery_notes.router)


@app.get("/health")
def health(session: SessionDep) -> dict[str, str]:
    """Liveness check that also proves the database is reachable."""
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
