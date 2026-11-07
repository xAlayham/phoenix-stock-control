from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://phoenix:phoenix@localhost:5433/phoenix"
    test_database_url: str = "postgresql+psycopg://phoenix:phoenix@localhost:5433/phoenix_test"
    # "development" or "production". Dangerous dev tools (e.g. the seed script) refuse to
    # run in production.
    environment: str = "development"
    # "Today" for stock movements is the date in the business's timezone, not the server's.
    business_timezone: str = "Asia/Riyadh"


settings = Settings()
