from typing import Any


class AppError(Exception):
    """An expected failure with a stable code, e.g. "item_not_found".

    Raised by endpoints and by domain code alike; the API turns it into
    {"error": {"code": ..., "message": ..., "details"?: ...}} with the given
    HTTP status. `details` carries data the frontend needs to explain the
    error, e.g. which items are short of stock.
    """

    def __init__(self, status_code: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
