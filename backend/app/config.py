"""App configuration. Every value comes from environment variables (the .env file).
Nothing secret is hardcoded here."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./pokebot.db"
    # Fernet key used to encrypt API keys, webhook URLs and passwords stored in the database.
    encryption_key: str = ""
    admin_username: str = "admin"
    admin_password: str = ""
    # Set to false only when testing on http://localhost.
    cookie_secure: bool = True
    session_hours: int = 24 * 7
    # Public address of the dashboard, used for links inside alerts.
    app_base_url: str = "http://localhost:8000"
    # Optional dead-man's-switch URL (e.g. https://hc-ping.com/...). The worker pings it every minute.
    healthchecks_ping_url: str = ""
    worker_concurrency: int = 8
    demo_mode: bool = False
    log_level: str = "INFO"
    frontend_dir: str = "/app/frontend_dist"
    heartbeat_file: str = "/tmp/worker_heartbeat"
    user_agent: str = "PokeRestockMonitor/1.0 (personal stock checker; low-frequency)"


@lru_cache
def get_settings() -> Settings:
    return Settings()
