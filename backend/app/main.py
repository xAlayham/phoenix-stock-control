from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_session

app = FastAPI(title="Phoenix Stock Control")

SessionDep = Annotated[Session, Depends(get_session)]


@app.get("/health")
def health(session: SessionDep) -> dict[str, str]:
    """Liveness check that also proves the database is reachable."""
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
