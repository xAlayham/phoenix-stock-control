"""Idempotency keys: a retried request is answered from memory, not done again.

A client sends `Idempotency-Key: <random id>` with an action, and the same key
with every retry of that action. The first request does the work; any repeat
gets the stored response back, with the header `Idempotent-Replayed: true`.

How the waiting works. The key row is inserted at the start of the request's
transaction. A second request with the same key, arriving while the first is
still running, blocks on that INSERT (the key is the primary key) until the
first transaction ends:
  - first committed: the INSERT does nothing, and the stored response is replayed
  - first rolled back (it failed): the INSERT succeeds, and this request runs
So only successful responses are remembered, and a failed action can be retried.

This takes the key row's lock first, before any other lock the action takes.
"""

import hashlib
import json
from collections.abc import Callable
from typing import Annotated

from fastapi import Header, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import IdempotencyRecord

IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", min_length=1, max_length=100),
]

REPLAYED_HEADER = "Idempotent-Replayed"


def fingerprint(endpoint: str, body: BaseModel | None = None, user_id: int | None = None) -> str:
    """What the request asked for, as a hash: the endpoint, its body and who sent it.

    Including the user means a key can't be used to read another user's response.
    """
    payload = {
        "endpoint": endpoint,
        "body": body.model_dump(mode="json") if body else None,
        "user": user_id,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def run_idempotent[T](
    session: Session,
    key: str | None,
    request_hash: str,
    action: Callable[[], T],
    serialize: Callable[[T], BaseModel],
    status_code: int = status.HTTP_200_OK,
) -> JSONResponse:
    """Run `action`, turn its result into the response with `serialize`, and
    commit; or replay the stored response for a repeated key.

    Without a key the action simply runs: the header is optional, so the API
    still works from /docs or curl, without the retry protection.
    """

    def respond() -> dict:
        result = action()
        # Re-read what the database stored (e.g. 10 becomes 10.000), so the
        # response looks exactly like a later GET of the same thing.
        session.flush()
        session.expire_all()
        return serialize(result).model_dump(mode="json")

    if key is None:
        body = respond()
        session.commit()
        return JSONResponse(body, status_code=status_code)

    claimed = session.execute(
        insert(IdempotencyRecord)
        .values(key=key, request_hash=request_hash)
        .on_conflict_do_nothing(index_elements=["key"])
        .returning(IdempotencyRecord.key)
    ).scalar_one_or_none()

    if claimed is None:
        # Someone already used this key and committed: answer from memory.
        record = session.get(IdempotencyRecord, key, populate_existing=True)
        assert record is not None  # it was committed, or our INSERT would have succeeded
        if record.request_hash != request_hash:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "idempotency_key_reused",
                "This Idempotency-Key was already used for a different request",
            )
        return JSONResponse(
            record.response_body,
            status_code=record.response_status,
            headers={REPLAYED_HEADER: "true"},
        )

    body = respond()
    record = session.get(IdempotencyRecord, key)
    record.response_status = status_code
    record.response_body = body
    session.commit()  # the work and its remembered response, together
    return JSONResponse(body, status_code=status_code)
