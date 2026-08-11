from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    public_base_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    pubsub_webhook_path: str = "/api/webhooks/google/pubsub"

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/meeting_copilot"
    redis_url: str = "redis://localhost:6379/0"

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:3000/api/auth/google/callback"
    google_project_id: str = ""
    google_pubsub_topic: str = "meeting-copilot-events"
    google_pubsub_subscription: str = "meeting-copilot-push"
    google_application_credentials: str = ""

    token_encryption_key: str = ""
    session_secret: str = "dev-session-secret-change-me"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    access_cookie_name: str = "access_token"
    csrf_cookie_name: str = "csrf_token"
    csrf_header_name: str = "X-CSRF-Token"
    access_token_expire_minutes: int = 60 * 24 * 7

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    ai_max_transcript_chars: int = 60000
    ai_chunk_size_chars: int = 20000

    @property
    def pubsub_topic_path(self) -> str:
        return f"projects/{self.google_project_id}/topics/{self.google_pubsub_topic}"

    @property
    def webhook_audience(self) -> str:
        base = self.public_base_url.rstrip("/")
        path = self.pubsub_webhook_path if self.pubsub_webhook_path.startswith("/") else f"/{self.pubsub_webhook_path}"
        return f"{base}{path}"

    @property
    def google_oauth_scopes(self) -> list[str]:
        return [
            "openid",
            "email",
            "profile",
            "https://www.googleapis.com/auth/meetings.space.readonly",
            "https://www.googleapis.com/auth/userinfo.profile",
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
