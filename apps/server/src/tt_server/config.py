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
    # SMS provider (TQ1 open): "log" writes instead of sending. sms_outbox_file collects what would be sent.
    sms_provider: str = "log"
    sms_outbox_file: str = ""
    # Attention escalation for unacknowledged alerts (T-EDGE-5), in seconds. Sites can override in settings.
    attention_banner_after_s: int = 60
    attention_page_after_s: int = 180
    # Trek start needs a checked clock (T-EDGE-8). Tests turn this off; the demo seed checks the clock.
    require_clock_check: bool = True
    # How often the field-station worker runs rules, paging and delivery.
    worker_interval_s: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
