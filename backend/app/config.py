from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"

    # gmail.modify covers reading messages + moving to Trash (but NOT permanent delete).
    # gmail.send is needed to send mailto-style unsubscribe emails on the user's behalf.
    google_scopes: list[str] = [
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/gmail.send",
        "openid",
        "email",
        "profile",
    ]

    session_secret: str = "dev-insecure-change-me"
    fernet_key: str = ""  # blank => derived from session_secret (dev only)
    db_path: str = "unsubscriber.db"
    frontend_origin: str = "http://localhost:5173"
    scan_max_messages: int = 800


@lru_cache
def get_settings() -> Settings:
    return Settings()
