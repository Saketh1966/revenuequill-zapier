"""Configuration for RevenueQuill."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment settings for RevenueQuill."""

    model_config = SettingsConfigDict(env_prefix="REVENUEQUILL_", env_file=".env", extra="ignore")

    db_path: str = "data/revenuequill.db"
    api_key: str = "dev-revenuequill-key-change-me"
    host: str = "127.0.0.1"
    port: int = 8000
    draft_only_dunning: bool = True


def get_settings() -> Settings:
    """Return configured Settings instance."""
    return Settings()
