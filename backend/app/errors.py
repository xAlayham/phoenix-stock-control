class AppError(Exception):
    """An expected failure with a stable code, e.g. "item_not_found".

    Raised by endpoints and by domain code alike; the API turns it into
    {"error": {"code": ..., "message": ...}} with the given HTTP status.
    """

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
