from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "EduQuality AI"
    app_env: str = "development"
    postgres_user: str = "eduquality"
    postgres_password: str = "eduquality"
    postgres_db: str = "eduquality"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    secret_key: str = "dev-only-change-me"
    access_token_expire_minutes: int = Field(default=480, gt=0)
    cors_origins: str = "http://localhost:5173"
    allowed_hosts: str = "localhost,127.0.0.1"

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"

    resend_api_key: str = ""
    resend_from_email: str = ""
    frontend_base_url: str = "http://localhost:5173"
    invitation_ttl_hours: int = Field(default=24, gt=0)

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @model_validator(mode="after")
    def validate_runtime_security(self):
        environment = self.app_env.strip().lower()
        if environment not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test, or production")

        if self.is_production:
            if len(self.secret_key) < 32 or self.secret_key == "dev-only-change-me":
                raise ValueError("SECRET_KEY must be a unique value of at least 32 characters in production")
            if self.postgres_password in {"", "eduquality", "postgres", "password", "change-me"}:
                raise ValueError("POSTGRES_PASSWORD must be changed in production")
            if self.access_token_expire_minutes > 120:
                raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must not exceed 120 in production")
            if not self.allowed_host_list:
                raise ValueError("ALLOWED_HOSTS must contain at least one production hostname")
            if not self.cors_origin_list or any(urlsplit(origin).scheme != "https" for origin in self.cors_origin_list):
                raise ValueError("CORS_ORIGINS must contain HTTPS origins only in production")
            if bool(self.google_client_id) != bool(self.google_client_secret):
                raise ValueError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be configured together")
            if self.google_client_id and urlsplit(self.google_redirect_uri).scheme != "https":
                raise ValueError("GOOGLE_REDIRECT_URI must use HTTPS when Google OAuth is enabled")
            if urlsplit(self.frontend_base_url).scheme != "https":
                raise ValueError("FRONTEND_BASE_URL must use HTTPS in production")
        return self

    @property
    def database_url(self) -> str:
        from sqlalchemy.engine import URL

        return URL.create(
            "postgresql+psycopg2",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",") if host.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
