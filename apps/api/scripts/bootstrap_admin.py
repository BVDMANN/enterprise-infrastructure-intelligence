"""One-time interactive bootstrap for the first EII administrator.

Run after applying Alembic migrations:
    cd apps/api && python -m scripts.bootstrap_admin

No default credentials or password command-line arguments are accepted.
The PostgreSQL table lock makes the empty-database check safe against
concurrent bootstrap attempts.
"""

from __future__ import annotations

import getpass
from ipaddress import ip_address

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.identity import Membership, Organization, User
from app.services.organizations import (
    OrganizationValidationError,
    validate_slug,
)
from app.services.passwords import hash_password
from app.services.rbac import create_default_roles_for_organization


_LIBPQ_CONNECTION_OVERRIDES = frozenset(
    {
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
    }
)


def _normalized_database_host(host: str | None) -> str | None:
    """Treat localhost and canonical loopback addresses as the same local target."""
    if host is None:
        return None

    normalized = host.rstrip(".").lower()
    if normalized == "localhost":
        return "loopback"

    try:
        address = ip_address(normalized)
    except ValueError:
        return normalized

    if address in {ip_address("127.0.0.1"), ip_address("::1")}:
        return "loopback"
    return normalized


def _reject_libpq_connection_overrides(url, variable_name: str) -> None:
    """Reject query parameters that can replace libpq's target or login identity."""
    overrides = sorted(
        {key.lower() for key in url.query} & _LIBPQ_CONNECTION_OVERRIDES
    )
    if overrides:
        names = ", ".join(overrides)
        raise SystemExit(
            f"{variable_name} must not contain libpq connection overrides: {names}."
        )


def _create_bootstrap_session():
    """Create a one-off session with the dedicated, non-runtime migration URL."""
    migration_url = settings.migration_database_url
    if not migration_url:
        raise SystemExit(
            "MIGRATION_DATABASE_URL is required; refusing to bootstrap through "
            "the least-privilege runtime DATABASE_URL."
        )

    runtime_url_object = make_url(settings.database_url)
    migration_url_object = make_url(migration_url)
    if (
        runtime_url_object.get_backend_name() != "postgresql"
        or migration_url_object.get_backend_name() != "postgresql"
    ):
        raise SystemExit("Bootstrap is supported only against PostgreSQL.")

    _reject_libpq_connection_overrides(runtime_url_object, "DATABASE_URL")
    _reject_libpq_connection_overrides(
        migration_url_object, "MIGRATION_DATABASE_URL"
    )

    same_database_target = (
        _normalized_database_host(runtime_url_object.host)
        == _normalized_database_host(migration_url_object.host)
        and (runtime_url_object.port or 5432)
        == (migration_url_object.port or 5432)
        and runtime_url_object.database == migration_url_object.database
    )
    if not same_database_target:
        raise SystemExit(
            "MIGRATION_DATABASE_URL must target the same PostgreSQL host, port, "
            "and database as DATABASE_URL."
        )

    runtime_username = runtime_url_object.username
    migration_username = migration_url_object.username
    if not migration_username or migration_username == runtime_username:
        raise SystemExit(
            "MIGRATION_DATABASE_URL must use a distinct migrator account, not "
            "the application runtime account."
        )

    engine = create_engine(migration_url, pool_pre_ping=True)
    if engine.dialect.name != "postgresql":
        engine.dispose()
        raise SystemExit("Bootstrap is supported only against PostgreSQL.")

    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    return engine, db


def main() -> None:
    """Create the first user and their initial organization owner membership."""
    email = input("Administrator email: ").strip().lower()
    display_name = input("Administrator display name: ").strip()
    organization_name = input("Initial organization name: ").strip()
    slug = input("Organization slug (lowercase, hyphen-separated): ").strip().lower()

    if "@" not in email or len(email) > 320:
        raise SystemExit("Invalid email address.")
    if not display_name or len(display_name) > 255:
        raise SystemExit("Display name is required (max 255 characters).")
    if not organization_name or len(organization_name) > 255:
        raise SystemExit("Organization name is required (max 255 characters).")
    try:
        slug = validate_slug(slug)
    except OrganizationValidationError as exc:
        raise SystemExit(str(exc)) from exc

    password = getpass.getpass("Administrator password (12–128 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    password_hash = hash_password(password)

    engine, db = _create_bootstrap_session()
    try:
        db.execute(text("LOCK TABLE users IN EXCLUSIVE MODE"))
        existing_users = db.scalar(select(func.count()).select_from(User))
        if existing_users:
            raise SystemExit(
                "Bootstrap refused: users already exist. Use the normal account provisioning flow."
            )

        user = User(
            email=email,
            display_name=display_name,
            password_hash=password_hash,
            is_active=True,
        )
        organization = Organization(name=organization_name, slug=slug)
        db.add_all([user, organization])
        db.flush()
        roles = create_default_roles_for_organization(db, organization.id)
        owner_role = next((role for role in roles if role.name == "owner"), None)
        if owner_role is None:  # pragma: no cover - roles are always created
            raise SystemExit("System owner role was not created")
        db.add(
            Membership(
                organization_id=organization.id,
                user_id=user.id,
                role_id=owner_role.id,
            )
        )
        db.commit()
        print(f"Initial administrator created: {user.email}")
        print(f"Organization created: {organization.slug}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    main()
