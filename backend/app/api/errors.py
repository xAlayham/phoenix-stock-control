from sqlalchemy.exc import IntegrityError


def violated_constraint(exc: IntegrityError) -> str | None:
    """Name of the database constraint that rejected a write, e.g. "uq_items_code"."""
    diag = getattr(exc.orig, "diag", None)
    return getattr(diag, "constraint_name", None)
