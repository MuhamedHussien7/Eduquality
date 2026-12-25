import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.core.config import Settings


def production_settings(**overrides):
    values = {
        "app_env": "production",
        "secret_key": "a-unique-production-secret-key-with-more-than-32-bytes",
        "postgres_password": "a-strong-db-password-that-is-not-a-default",
        "cors_origins": "https://app.example.com",
        "allowed_hosts": "app.example.com,api.example.com",
        "google_redirect_uri": "https://api.example.com/api/v1/auth/google/callback",
        "frontend_base_url": "https://app.example.com",
        "access_token_expire_minutes": 60,
    }
    values.update(overrides)
    return Settings(**values)


def test_production_settings_accept_secure_configuration():
    settings = production_settings()
    assert settings.is_production is True
    assert settings.allowed_host_list == ["app.example.com", "api.example.com"]
    assert settings.cors_origin_list == ["https://app.example.com"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"secret_key": "dev-only-change-me"},
        {"secret_key": "too-short"},
        {"postgres_password": "eduquality"},
        {"cors_origins": "http://app.example.com"},
        {"google_redirect_uri": "http://api.example.com/callback"},
        {"frontend_base_url": "http://app.example.com"},
        {"allowed_hosts": " , "},
        {"access_token_expire_minutes": 480},
    ],
)
def test_production_settings_reject_insecure_values(overrides):
    with pytest.raises(ValidationError):
        production_settings(**overrides)


def test_database_url_safely_encodes_special_password_characters():
    settings = Settings(
        postgres_user="eduquality",
        postgres_password="p@ss:/?#word",
        postgres_host="db",
        postgres_db="eduquality",
    )
    parsed = make_url(settings.database_url)
    assert parsed.password == "p@ss:/?#word"
    assert parsed.host == "db"
