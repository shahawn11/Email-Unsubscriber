from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"

    # gmail.modify covers reading messages + moving to Trash (but NOT permanent delete).
    # gmail.send is needed to send mailto-style unsubscribe emails on the user's behalf.
    # The mailbox address is read via users().getProfile, so no openid/email/profile needed.
    google_scopes: list[str] = [
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/gmail.send",
    ]

    # --- Microsoft / Outlook (Graph) ---
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_redirect_uri: str = "http://localhost:8000/auth/microsoft/callback"
    # "common" = any personal or work/school account. Use a tenant id to restrict.
    microsoft_authority: str = "https://login.microsoftonline.com/common"
    # MSAL adds openid/profile/offline_access automatically; refresh tokens require offline_access.
    microsoft_scopes: list[str] = ["Mail.ReadWrite", "Mail.Send", "User.Read"]

    session_secret: str = "dev-insecure-change-me"
    fernet_key: str = ""  # blank => derived from session_secret (dev only)
    db_path: str = "unsubscriber.db"
    frontend_origin: str = "http://localhost:5173"
    scan_max_messages: int = 800


@lru_cache
def get_settings() -> Settings:
    return Settings()
