from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration from environment variables prefixed TT_."""

    model_config = SettingsConfigDict(env_prefix="TT_", env_file=".env", extra="ignore")

    role: Literal["field", "cloud", "camp"] = "field"
    database_url: str = "postgresql+psycopg://tt@127.0.0.1:55432/tt_dev"
    # Site this node serves (field and camp roles). Cloud serves all sites.
    site_id: str | None = None
    # Session lifetime for dashboard logins (one shift, doc 11 §11.4).
    session_hours: int = 12
    # Step-up window for sensitive actions (T-ROLE-4).
    stepup_minutes: int = 10
    # Guide PIN lock-out (T-ROLE-5).
    pin_max_attempts: int = 5
    # Folder with the built screens (apps/web/dist) to serve at "/"; empty to disable.
    web_dist: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
