"""Characterize the current direct-GUC tenant-context trust gap.

This test is intentionally expected to pass while arbitrary SQL can still
change the transaction-local tenant GUCs. A passing test reproduces the
security gap; it is not evidence that tenant isolation is production-ready.
Invert the assertion when the DB-side HMAC trust boundary is integrated.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db.tenant_context import set_current_organization

pytestmark = pytest.mark.skipif(
    os.getenv("EII_POSTGRES_RLS_APPLICATION") != "1",
    reason="Requires the least-privilege application PostgreSQL integration job.",
)


def _set_context(connection, organization_id, user_id) -> None:
    """Establish context through the same helper used by application code."""
    with Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    ) as db:
        set_current_organization(db, organization_id, user_id)
        db.commit()


def test_runtime_role_can_forge_tenant_context_with_direct_set_config() -> None:
    """Prove raw SQL can switch from tenant A to valid tenant B in one transaction."""
    runtime_url = os.environ.get("DATABASE_URL")
    migration_url = os.environ.get("MIGRATION_DATABASE_URL")
    assert runtime_url, "DATABASE_URL must use the non-superuser runtime role."
    assert migration_url, "MIGRATION_DATABASE_URL must use the migrator role."

    runtime_role = os.getenv("EII_RUNTIME_ROLE", "eii_runtime")
    migrator_role = os.getenv("EII_MIGRATOR_ROLE", "eii_migrator")
    runtime_engine = create_engine(
        runtime_url,
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
    )
    migrator_engine = create_engine(migration_url, pool_pre_ping=True)

    suffix = uuid4().hex
    organization_a = uuid4()
    organization_b = uuid4()
    user_a = uuid4()
    user_b = uuid4()
    role_a = uuid4()
    role_b = uuid4()
    membership_a = uuid4()
    membership_b = uuid4()
    asset_a = uuid4()
    asset_b = uuid4()

    try:
        # Seed two valid tenants and active memberships through the migrator.
        with migrator_engine.begin() as connection:
            assert connection.scalar(text("SELECT current_user")) == migrator_role

            connection.execute(
                text(
                    "INSERT INTO organizations (id, name, slug) "
                    "VALUES (:id, :name, :slug)"
                ),
                [
                    {
                        "id": organization_a,
                        "name": f"GUC A {suffix}",
                        "slug": f"guc-a-{suffix}",
                    },
                    {
                        "id": organization_b,
                        "name": f"GUC B {suffix}",
                        "slug": f"guc-b-{suffix}",
                    },
                ],
            )
            connection.execute(
                text(
                    "INSERT INTO users (id, email, display_name, is_active) "
                    "VALUES (:id, :email, :display_name, true)"
                ),
                [
                    {
                        "id": user_a,
                        "email": f"guc-a-{suffix}@example.test",
                        "display_name": "GUC User A",
                    },
                    {
                        "id": user_b,
                        "email": f"guc-b-{suffix}@example.test",
                        "display_name": "GUC User B",
                    },
                ],
            )
            connection.execute(
                text(
                    "INSERT INTO roles "
                    "(id, organization_id, name, description, is_system) "
                    "VALUES (:id, :organization_id, 'owner', 'GUC test owner', true)"
                ),
                [
                    {"id": role_a, "organization_id": organization_a},
                    {"id": role_b, "organization_id": organization_b},
                ],
            )
            connection.execute(
                text(
                    "INSERT INTO memberships "
                    "(id, organization_id, user_id, role_id) "
                    "VALUES (:id, :organization_id, :user_id, :role_id)"
                ),
                [
                    {
                        "id": membership_a,
                        "organization_id": organization_a,
                        "user_id": user_a,
                        "role_id": role_a,
                    },
                    {
                        "id": membership_b,
                        "organization_id": organization_b,
                        "user_id": user_b,
                        "role_id": role_b,
                    },
                ],
            )

        # Create one RLS-protected asset per tenant under its valid context.
        for organization_id, user_id, asset_id, label in (
            (organization_a, user_a, asset_a, "Tenant A asset"),
            (organization_b, user_b, asset_b, "Tenant B asset"),
        ):
            with migrator_engine.begin() as connection:
                _set_context(connection, organization_id, user_id)
                connection.execute(
                    text(
                        "INSERT INTO infrastructure_assets "
                        "(id, organization_id, name, asset_type) "
                        "VALUES (:id, :organization_id, :name, 'server')"
                    ),
                    {
                        "id": asset_id,
                        "organization_id": organization_id,
                        "name": f"{label} {suffix}",
                    },
                )

        # The runtime login is neither superuser nor BYPASSRLS. The only
        # capability exercised below is its ability to set custom GUC values.
        with runtime_engine.begin() as connection:
            assert connection.scalar(text("SELECT current_user")) == runtime_role
            role_flags = connection.execute(
                text(
                    "SELECT rolsuper, rolbypassrls FROM pg_roles "
                    "WHERE rolname = :role"
                ),
                {"role": runtime_role},
            ).one()
            assert role_flags.rolsuper is False
            assert role_flags.rolbypassrls is False

            table_flags = connection.execute(
                text(
                    "SELECT relrowsecurity, relforcerowsecurity, "
                    "pg_get_userbyid(relowner) "
                    "FROM pg_class "
                    "WHERE oid = 'public.infrastructure_assets'::regclass"
                )
            ).one()
            assert table_flags.relrowsecurity is True
            assert table_flags.relforcerowsecurity is True
            assert table_flags[2] == migrator_role

            # Application code establishes tenant A and RLS returns only A.
            _set_context(connection, organization_a, user_a)
            assert connection.scalars(
                text("SELECT id FROM infrastructure_assets ORDER BY id")
            ).all() == [asset_a]

            # This deliberately bypasses the Python helper's immutability
            # check. PostgreSQL accepts the raw custom-GUC mutation for the
            # runtime role, and the RLS policy then authorizes valid tenant B.
            connection.execute(
                text(
                    "SELECT "
                    "set_config('app.current_organization_id', :organization_id, "
                    "true), set_config('app.current_user_id', :user_id, true)"
                    "set_config('app.current_user_id', :user_id, true)"
                ),
                {
                    "organization_id": str(organization_b),
                    "user_id": str(user_b),
                },
            )
            assert connection.scalars(
                text("SELECT id FROM infrastructure_assets ORDER BY id")
            ).all() == [asset_b]
    finally:
        runtime_engine.dispose()
        migrator_engine.dispose()
