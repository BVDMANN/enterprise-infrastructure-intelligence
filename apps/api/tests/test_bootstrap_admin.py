from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import bootstrap_admin


def test_bootstrap_requires_explicit_migration_database_url(monkeypatch):
    monkeypatch.setattr(bootstrap_admin.settings, "migration_database_url", None)

    with pytest.raises(SystemExit, match="MIGRATION_DATABASE_URL is required"):
        bootstrap_admin._create_bootstrap_session()


def test_bootstrap_rejects_the_runtime_database_account(monkeypatch):
    runtime_url = "postgresql+psycopg://eii_runtime:placeholder@localhost:5432/eii"
    monkeypatch.setattr(bootstrap_admin.settings, "database_url", runtime_url)
    monkeypatch.setattr(
        bootstrap_admin.settings,
        "migration_database_url",
        "postgresql+psycopg://eii_runtime:placeholder@localhost:5432/eii",
    )

    with pytest.raises(SystemExit, match="distinct migrator account"):
        bootstrap_admin._create_bootstrap_session()


def test_bootstrap_uses_the_distinct_migration_database_url(monkeypatch):
    runtime_url = "postgresql+psycopg://eii_runtime:placeholder@localhost:5432/eii"
    migration_url = (
        "postgresql+psycopg://eii_migrator:placeholder@127.0.0.1:5432/eii"
        "?sslmode=require"
    )
    engine = SimpleNamespace(
        dialect=SimpleNamespace(name="postgresql"),
        dispose=Mock(),
    )
    session = object()
    seen = {}

    monkeypatch.setattr(bootstrap_admin.settings, "database_url", runtime_url)
    monkeypatch.setattr(
        bootstrap_admin.settings, "migration_database_url", migration_url
    )

    def fake_create_engine(url, **kwargs):
        seen["url"] = url
        seen["kwargs"] = kwargs
        return engine

    def fake_sessionmaker(**kwargs):
        seen["sessionmaker"] = kwargs
        return lambda: session

    monkeypatch.setattr(bootstrap_admin, "create_engine", fake_create_engine)
    monkeypatch.setattr(bootstrap_admin, "sessionmaker", fake_sessionmaker)

    actual_engine, actual_session = bootstrap_admin._create_bootstrap_session()

    assert actual_engine is engine
    assert actual_session is session
    assert seen["url"] == migration_url
    assert seen["kwargs"] == {"pool_pre_ping": True}
    assert seen["sessionmaker"] == {
        "autocommit": False,
        "autoflush": False,
        "bind": engine,
    }


@pytest.mark.parametrize(
    "migration_url",
    [
        "postgresql+psycopg://eii_migrator:placeholder@db:5432/eii",
        "postgresql+psycopg://eii_migrator:placeholder@localhost:5433/eii",
        "postgresql+psycopg://eii_migrator:placeholder@localhost:5432/other",
        "postgresql+psycopg://eii_migrator:placeholder@127.0.0.2:5432/eii",
    ],
)
def test_bootstrap_rejects_a_different_postgresql_target(monkeypatch, migration_url):
    runtime_url = "postgresql+psycopg://eii_runtime:placeholder@localhost:5432/eii"
    create_engine = Mock()
    monkeypatch.setattr(bootstrap_admin.settings, "database_url", runtime_url)
    monkeypatch.setattr(
        bootstrap_admin.settings, "migration_database_url", migration_url
    )
    monkeypatch.setattr(bootstrap_admin, "create_engine", create_engine)

    with pytest.raises(SystemExit, match="same PostgreSQL host, port, and database"):
        bootstrap_admin._create_bootstrap_session()

    create_engine.assert_not_called()


@pytest.mark.parametrize("url_name", ["runtime", "migration"])
@pytest.mark.parametrize(
    "parameter",
    [
        "database",
        "dbname",
        "host",
        "hostaddr",
        "load_balance_hosts",
        "options",
        "port",
        "replication",
        "service",
        "servicefile",
        "target_session_attrs",
        "user",
    ],
)
def test_bootstrap_rejects_libpq_connection_overrides(
    monkeypatch, url_name, parameter
):
    runtime_url = "postgresql+psycopg://eii_runtime:placeholder@localhost:5432/eii"
    migration_url = (
        "postgresql+psycopg://eii_migrator:placeholder@localhost:5432/eii"
    )
    if url_name == "runtime":
        runtime_url = f"{runtime_url}?{parameter}=override"
    else:
        migration_url = f"{migration_url}?{parameter}=override"

    create_engine = Mock()
    monkeypatch.setattr(bootstrap_admin.settings, "database_url", runtime_url)
    monkeypatch.setattr(
        bootstrap_admin.settings, "migration_database_url", migration_url
    )
    monkeypatch.setattr(bootstrap_admin, "create_engine", create_engine)

    with pytest.raises(
        SystemExit, match="must not contain libpq connection overrides"
    ):
        bootstrap_admin._create_bootstrap_session()

    create_engine.assert_not_called()


def test_bootstrap_rejects_non_postgresql_migration_url(monkeypatch):
    migration_url = "sqlite+pysqlite:///:memory:"
    create_engine = Mock()
    monkeypatch.setattr(
        bootstrap_admin.settings,
        "database_url",
        "postgresql+psycopg://eii_runtime:placeholder@localhost:5432/eii",
    )
    monkeypatch.setattr(
        bootstrap_admin.settings, "migration_database_url", migration_url
    )
    monkeypatch.setattr(bootstrap_admin, "create_engine", create_engine)

    with pytest.raises(SystemExit, match="PostgreSQL"):
        bootstrap_admin._create_bootstrap_session()

    create_engine.assert_not_called()


def test_bootstrap_rejects_a_non_postgresql_runtime_url(monkeypatch):
    create_engine = Mock()
    monkeypatch.setattr(
        bootstrap_admin.settings, "database_url", "sqlite+pysqlite:///:memory:"
    )
    monkeypatch.setattr(
        bootstrap_admin.settings,
        "migration_database_url",
        "postgresql+psycopg://eii_migrator:placeholder@localhost:5432/eii",
    )
    monkeypatch.setattr(bootstrap_admin, "create_engine", create_engine)

    with pytest.raises(SystemExit, match="PostgreSQL"):
        bootstrap_admin._create_bootstrap_session()

    create_engine.assert_not_called()
