"""Specs for configuration, and for refusing to start up insecurely.

The signing secret has a development default so the project runs straight
after a clone. That convenience becomes a hole the moment the same default
reaches a public host: anyone who has read the repository can mint an admin
token. A warning in the log is not enough, because nobody reads startup logs
until something is already wrong.
"""

import pytest

from app.config import DEFAULT_JWT_SECRET, get_settings

REAL_SECRET = "a-long-random-value-generated-with-secrets-token-urlsafe"


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class TestDefaults:
    def test_runs_in_development_by_default(self, monkeypatch):
        monkeypatch.delenv("ENVIRONMENT", raising=False)
        monkeypatch.delenv("JWT_SECRET", raising=False)

        settings = get_settings()

        assert settings.environment == "development"
        assert settings.is_production is False

    def test_allows_the_development_secret_locally(self, monkeypatch):
        monkeypatch.delenv("ENVIRONMENT", raising=False)
        monkeypatch.delenv("JWT_SECRET", raising=False)

        settings = get_settings()

        assert settings.jwt_secret == DEFAULT_JWT_SECRET
        assert settings.is_using_default_secret is True

    def test_reads_the_cors_origins_as_a_list(self, monkeypatch):
        monkeypatch.setenv("CORS_ORIGIN", "https://a.example.com, https://b.example.com")

        assert get_settings().cors_origins == (
            "https://a.example.com",
            "https://b.example.com",
        )

    def test_rejects_a_token_lifetime_that_is_not_a_number(self, monkeypatch):
        monkeypatch.setenv("JWT_TTL_SECONDS", "half an hour")

        with pytest.raises(RuntimeError):
            get_settings()


class TestProductionGuards:
    def test_refuses_to_start_in_production_with_the_default_secret(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.delenv("JWT_SECRET", raising=False)

        with pytest.raises(RuntimeError) as caught:
            get_settings()

        assert "JWT_SECRET" in str(caught.value)

    def test_refuses_a_secret_that_is_too_short_to_be_random(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("JWT_SECRET", "hunter2")

        with pytest.raises(RuntimeError):
            get_settings()

    def test_starts_in_production_with_a_real_secret(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("JWT_SECRET", REAL_SECRET)

        settings = get_settings()

        assert settings.is_production is True
        assert settings.is_using_default_secret is False

    @pytest.mark.parametrize("value", ["production", "PRODUCTION", " Production "])
    def test_recognises_production_however_it_is_written(self, monkeypatch, value):
        monkeypatch.setenv("ENVIRONMENT", value)
        monkeypatch.setenv("JWT_SECRET", REAL_SECRET)

        assert get_settings().is_production is True
