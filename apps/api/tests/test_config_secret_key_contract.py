import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_SECRET_KEY, Settings


def test_production_rejects_development_secret_placeholder() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY must be set explicitly"):
        Settings(_env_file=None, api_env="production", secret_key=DEFAULT_SECRET_KEY)


def test_production_accepts_explicit_secret_key() -> None:
    configured = Settings(
        _env_file=None,
        api_env="production",
        secret_key="test-only-explicit-secret-for-config-contract",
    )

    assert configured.secret_key == "test-only-explicit-secret-for-config-contract"


def test_development_accepts_development_secret_placeholder() -> None:
    configured = Settings(
        _env_file=None,
        api_env="development",
        secret_key=DEFAULT_SECRET_KEY,
    )

    assert configured.secret_key == DEFAULT_SECRET_KEY
