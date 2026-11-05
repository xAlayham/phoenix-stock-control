# Import every model module here, so Base.metadata knows all tables.
# Alembic autogenerate (migrations/env.py) imports this package.
from app.models.unit import Unit

__all__ = ["Unit"]
