from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration from environment variables prefixed TT_."""

    model_config = SettingsConfigDict(env_prefix="TT_", env_file=".env", extra="ignore", protected_namespaces=("settings_",))

    role: Literal["field", "cloud", "camp"] = "field"
    database_url: str = "postgresql+psycopg://tt@127.0.0.1:55432/tt_dev"
    # Site this node serves (field and camp roles). Cloud serves all sites.
    site_id: str | None = None
    # Session lifetime for dashboard logins (one shift, doc 11 §11.4).
    session_hours: int = 12
    # Wrong logins or step-up codes allowed per username in 15 minutes before it waits (brute-force guard).
    login_max_failures: int = 8
    # Wrong logins, PINs or codes from one client address in 15 minutes, across all usernames (VAPT F4).
    login_ip_max_failures: int = 30
    # Logs: "json" (one JSON object per line, T-OPS-6) or "text". /metrics needs this token from other machines.
    log_format: str = "json"
    metrics_token: str | None = None
    # Booking API requests per minute per API key (T-REG-3, E-BK-6). Over it: 429 with Retry-After.
    api_key_per_minute: int = 120
    # Mark the session cookie Secure. Turn on wherever the app is served over HTTPS (T-SEC-4); off only for plain
    # HTTP on a test machine.
    cookie_secure: bool = False
    # Real deployments (compose sets it; the cloud role always): refuse to start with default secrets, a short media
    # token or insecure cookies (VAPT F3). Off only for tests and a developer's own machine.
    strict_config: bool = False
    # Staff log in with username and password. Set true to also ask for the authenticator code at login (D76).
    # Risky actions always ask for the code (step-up, T-ROLE-4), whatever this says.
    login_code_required: bool = False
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

    # Night rule (T-MD-9): no drone checks after dusk without thermal. Only browser tests and demos run at any hour
    # turn this off; the readiness check fails while it is off.
    night_rule: bool = True

    # ---- drones and video (R1 step 7) ----
    # Address drones and relay apps push to, as seen from the site Wi-Fi (shown with a QR code per patrol).
    media_host: str = "field-station.local"
    rtmp_port: int = 1935
    rtsp_port: int = 8554
    srt_port: int = 8890
    # Internal addresses of the media server (MediaMTX) on this machine.
    media_rtsp_internal: str = "rtsp://127.0.0.1:8554"
    media_webrtc_internal: str = "http://127.0.0.1:8889"
    # Shared secret the station's own readers (analysis, dashboard playback) use with the media server.
    media_read_token: str = "change-me-station-read-token"  # = DEFAULT_MEDIA_READ_TOKEN
    # Where the media server asks the station whether a stream may publish or play (in the installer's containers the
    # app is not on 127.0.0.1 as seen from the media server).
    media_auth_url: str = "http://127.0.0.1:8000/media/auth"
    # Networks the station's own video readers come from (analysis and dashboard playback). Loopback by default; the
    # installer adds its private container network.
    media_reader_networks: str = "127.0.0.0/8,::1/128"
    # Who may call /media/auth (the media server). Empty allows anyone: only for a developer's machine and tests.
    media_auth_callers: str = ""
    # Detector: "test-marker" (pipeline tests only) or a model id from the registry manifest (T-AI-1).
    detector: str = "test-marker"
    model_registry: str = ""
    model_dir: str = ""
    # A second, slower model for falls (A4), run on one frame every `hazard_every_s` seconds. Empty: off.
    hazard_detector: str = ""
    hazard_every_s: float = 10.0
    release_build: bool = False
    # Live analysis rate and size (T-VID-2). Frames are dropped, never queued, when the station can't keep up.
    live_fps: float = 1.0  # a laptop processor (D74); 5 with an NVIDIA GPU
    analysis_width: int = 960
    analysis_height: int = 540
    min_person_conf: float = 0.4
    # Sync (T-SYNC). node_id names this node in outbox rows and HLC stamps ("cloud" in the cloud). A field station
    # sets cloud_url and the field_station token it was enrolled with.
    node_id: str = "local"
    cloud_url: str = ""
    sync_token: str = ""
    sync_batch_bytes: int = 1_000_000
    sync_interval_s: int = 20
    # Where uploads, recordings and evidence frames are stored on the station.
    data_dir: str = "./var"
    # Webhooks go to public https URLs only. Tests and local demos may allow http and private addresses.
    webhook_allow_private: bool = False
    upload_max_mb: int = 8192
    # R3 camp kits (role "camp"): the control point this node is. Its rules run only for the groups it owns.
    # A base station may set its own base control point too; otherwise it runs for every group no camp owns.
    control_point_id: str = ""
    # LoRa (T-MD-7): "" (none), "serial:/dev/ttyUSB0" (a radio modem in transparent mode, one base64 line per
    # message), or "memory" (tests). Messages larger than lora_max_bytes are split.
    lora: str = ""
    lora_max_bytes: int = 200
    lora_max_hops: int = 3
    # Satellite messenger (T-MD-8): "manual" (the camp operator sends the text shown on screen), "http:<url>"
    # (a provider gateway that takes a POST), or "" (none). Status summary every satellite_every_h hours.
    satellite: str = ""
    # Live weather forecast (R4, F-OPS-2): "", "open-meteo" or "http:<url>". See weather.py.
    weather: str = ""
    satellite_every_h: float = 6
    satellite_max_chars: int = 160


DEFAULT_MEDIA_READ_TOKEN = "change-me-station-read-token"


def config_problems(s: Settings) -> list[str]:
    """Settings that are unsafe for a real deployment."""
    out = []
    if s.media_read_token == DEFAULT_MEDIA_READ_TOKEN or len(s.media_read_token) < 16:
        out.append("TT_MEDIA_READ_TOKEN is the default or shorter than 16 characters")
    if not s.cookie_secure:
        out.append("TT_COOKIE_SECURE is off (session cookies would be sent over plain HTTP)")
    if s.metrics_token is not None and 0 < len(s.metrics_token) < 16:
        out.append("TT_METRICS_TOKEN is shorter than 16 characters")
    if s.role != "cloud" and not s.media_auth_callers:
        out.append("TT_MEDIA_AUTH_CALLERS is empty (anyone could ask /media/auth)")
    if s.webhook_allow_private and s.role == "cloud":
        out.append("TT_WEBHOOK_ALLOW_PRIVATE is on in the cloud")
    return out


def check_config(s: Settings) -> None:
    """Stops startup when a real deployment has unsafe settings."""
    if not (s.strict_config or s.role == "cloud"):
        return
    problems = config_problems(s)
    if problems:
        raise SystemExit("Refusing to start with unsafe settings: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
