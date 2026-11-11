"""One error format for the whole API.

Every error response looks like:

    {"error": {"code": "item_code_taken", "message": "An item with this code already exists"}}

`code` is stable and meant for the frontend, which translates it. `message` is
English, for developers reading logs. Validation errors add a `fields` list.
"""

from decimal import Decimal

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.errors import AppError

__all__ = ["AppError", "register_error_handlers", "violated_constraint"]


def violated_constraint(exc: IntegrityError) -> str | None:
    """Name of the database constraint that rejected a write, e.g. "uq_items_code"."""
    diag = getattr(exc.orig, "diag", None)
    return getattr(diag, "constraint_name", None)


def _error_response(status_code: int, code: str, message: str, **extra: object) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, **extra}},
    )


async def _app_error(request: Request, exc: AppError) -> JSONResponse:
    # Decimals as strings, like every other response, so no precision is lost.
    details = jsonable_encoder(exc.details, custom_encoder={Decimal: str})
    extra = {} if exc.details is None else {"details": details}
    return _error_response(exc.status_code, exc.code, exc.message, **extra)


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = [
        {
            # loc is e.g. ("body", "code") or ("query", "q"); drop the location prefix
            "field": ".".join(str(part) for part in error["loc"][1:]) or str(error["loc"][0]),
            "code": error["type"],  # Pydantic's stable error type, e.g. "greater_than"
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    return _error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT, "validation_error", "Invalid request", fields=fields
    )


_HTTP_CODES = {
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
}


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Errors raised by the framework itself, e.g. a URL that doesn't exist."""
    code = _HTTP_CODES.get(exc.status_code, "http_error")
    return _error_response(exc.status_code, code, str(exc.detail))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
