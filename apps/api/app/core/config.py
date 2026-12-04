"""Application settings loaded from the environment (.env).

No real secret is stored here: values come from environment variables,
with development-only placeholders as defaults. In staging/production,
secrets come from a dedicated secret manager (e.g. HashiCorp Vault).
Settings() refuses the development SECRET_KEY placeholder unless
API_ENV is "development" (fail closed).
"""

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

#: Public development-only placeholder for SECRET_KEY. It must never be
#: used to sign sessions outside a development environment.
DEFAULT_SECRET_KEY = "change_me_dev_only"


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_env: str = "development"
    database_url: str = (
        "postgresql+psycopg://eii_runtime:change_me_runtime_dev_only@localhost:5432/eii"
    )
    # Optional, dedicated connection for Alembic. If unset, Alembic falls
    # back to the non-privileged runtime URL and schema changes fail closed.
    migration_database_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    secret_key: str = DEFAULT_SECRET_KEY
    cors_origins: list[str] = ["http://localhost:3000"]

    @model_validator(mode="after")
    def _reject_default_secret_key_outside_development(self) -> "Settings":
        """Fail closed: the public dev placeholder must never sign sessions.

        The default SECRET_KEY is only acceptable when API_ENV is
        "development" (the default, used by tests and local compose).
        Any other environment must provide a real SECRET_KEY.
        """
        if self.api_env != "development" and self.secret_key == DEFAULT_SECRET_KEY:
            raise ValueError(
                "SECRET_KEY must be set explicitly when API_ENV is not "
                "'development'; the development placeholder "
                f"'{DEFAULT_SECRET_KEY}' is not allowed."
            )
        return self

    @property
    def alembic_database_url(self) -> str:
        """Return the dedicated migration URL, or the non-privileged runtime URL."""
        return self.migration_database_url or self.database_url


settings = Settings()
