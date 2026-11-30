"""End-to-end bootstrap coverage against a disposable PostgreSQL database."""

from __future__ import annotations

import builtins
import os
import secrets

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.services.passwords import verify_password
from scripts import bootstrap_admin

pytestmark = pytest.mark.skipif(
    os.getenv("EII_POSTGRES_BOOTSTRAP_INTEGRATION") != "1",
    reason="Requires the dedicated PostgreSQL bootstrap integration job",
)


def _run_bootstrap(monkeypatch, email: str, slug: str, password: str) -> None:
    answers = iter(
        [
            email,
            "EII Bootstrap Integration",
            "EII Bootstrap Integration",
            slug,
        ]
    )
    monkeypatch.setattr(builtins, "input", lambda _prompt: next(answers))
    monkeypatch.setattr(
        bootstrap_admin.getpass,
        "getpass",
        lambda _prompt: password,
    )
    bootstrap_admin.main()


def test_first_admin_bootstrap_uses_migrator_and_refuses_a_second_run(
    monkeypatch, capsys
) -> None:
    """Create one real owner membership, then prove bootstrap is one-shot."""
    assert settings.migration_database_url is not None

    email = "bootstrap-admin@example.test"
    slug = "bootstrap-integration"
    password = secrets.token_urlsafe(24)
    observed_connection_users: list[str] = []
    observed_urls: list[str] = []
    original_create_engine = bootstrap_admin.create_engine

    def recording_create_engine(url, **kwargs):
        observed_urls.append(str(url))
        engine = original_create_engine(url, **kwargs)
        with engine.connect() as connection:
            observed_connection_users.append(
                connection.scalar(text("SELECT current_user"))
            )
        return engine

    monkeypatch.setattr(
        bootstrap_admin,
        "create_engine",
        recording_create_engine,
    )

    _run_bootstrap(monkeypatch, email, slug, password)

    assert len(observed_urls) == 1
    assert observed_urls[0] == settings.migration_database_url
    assert observed_connection_users == ["eii_migrator"]

    output = capsys.readouterr()
    assert email in output.out
    assert slug in output.out
    assert password not in output.out
    assert password not in output.err

    engine = original_create_engine(settings.migration_database_url)
    try:
        with engine.connect() as connection:
            assert (
                connection.scalar(
                    text("SELECT count(*) FROM users WHERE email = :email"),
                    {"email": email},
                )
                == 1
            )
            assert (
                connection.scalar(
                    text("SELECT count(*) FROM organizations WHERE slug = :slug"),
                    {"slug": slug},
                )
                == 1
            )
            stored_hash = connection.scalar(
                text("SELECT password_hash FROM users WHERE email = :email"),
                {"email": email},
            )
            assert isinstance(stored_hash, str)
            assert stored_hash.startswith("$argon2id$")
            assert stored_hash != password
            assert verify_password(password, stored_hash)

            owner_role = connection.scalar(
                text(
                    """
                    SELECT r.name
                    FROM memberships AS m
                    JOIN users AS u ON u.id = m.user_id
                    JOIN organizations AS o ON o.id = m.organization_id
                    JOIN roles AS r
                      ON r.id = m.role_id
                     AND r.organization_id = m.organization_id
                    WHERE u.email = :email AND o.slug = :slug
                    """
                ),
                {"email": email, "slug": slug},
            )
            assert owner_role == "owner"
    finally:
        engine.dispose()

    with pytest.raises(SystemExit, match="Bootstrap refused: users already exist"):
        _run_bootstrap(monkeypatch, email, slug, password)

    assert observed_connection_users == ["eii_migrator", "eii_migrator"]

    engine = original_create_engine(settings.migration_database_url)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM users")) == 1
            assert connection.scalar(text("SELECT count(*) FROM organizations")) == 1
            assert connection.scalar(text("SELECT count(*) FROM memberships")) == 1
    finally:
        engine.dispose()
