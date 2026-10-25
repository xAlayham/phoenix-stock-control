from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables or backend/.env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://phoenix:phoenix@localhost:5433/phoenix"
    test_database_url: str = "postgresql+psycopg://phoenix:phoenix@localhost:5433/phoenix_test"


settings = Settings()
