"""RLS integration against real application tables and the runtime role.

The CI PostgreSQL service is ephemeral. This test seeds uniquely identified
rows and leaves them in that disposable database; it never targets a shared
or production database.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.db.tenant_context import (
    TenantContextConflictError,
    set_current_agent_token_hash,
    set_current_organization,
)

pytestmark = pytest.mark.skipif(
    os.getenv("EII_POSTGRES_RLS_APPLICATION") != "1",
    reason="Requires the least-privilege application PostgreSQL integration job.",
)


def _set_context(connection, organization_id, user_id) -> None:
    """Exercise the production tenant-context helper inside the caller's transaction."""
    # The fixture owns the outer transaction. A savepoint-backed Session lets
    # the production helper run without committing or rolling back that transaction.
    with Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    ) as db:
        set_current_organization(db, organization_id, user_id)
        db.commit()


def _sqlstate(error: DBAPIError) -> str | None:
    return getattr(error.orig, "sqlstate", None) or getattr(error.orig, "pgcode", None)


def test_real_inventory_and_audit_tables_enforce_tenant_rls() -> None:
    """Verify fail-closed reads/writes with the actual eii_runtime login."""
    runtime_url = os.environ.get("DATABASE_URL")
    migration_url = os.environ.get("MIGRATION_DATABASE_URL")
    assert runtime_url, "DATABASE_URL must use the non-superuser runtime role."
    assert migration_url, "MIGRATION_DATABASE_URL must use the migrator role."

    runtime_role = os.getenv("EII_RUNTIME_ROLE", "eii_runtime")
    migrator_role = os.getenv("EII_MIGRATOR_ROLE", "eii_migrator")
    runtime_engine = create_engine(
        runtime_url, pool_size=1, max_overflow=0, pool_pre_ping=True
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
    event_a = uuid4()
    event_b = uuid4()

    try:
        # Validate role separation and seed the shared identity rows first.
        with migrator_engine.begin() as connection:
            assert connection.scalar(text("SELECT current_user")) == migrator_role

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
                    """
                    SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                           pg_get_userbyid(c.relowner)
                    FROM pg_class AS c
                    JOIN pg_namespace AS n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND c.relname IN ('audit_events', 'infrastructure_assets')
                    ORDER BY c.relname
                    """
                )
            ).all()
            assert len(table_flags) == 2
            for name, enabled, forced, owner in table_flags:
                assert enabled is True, name
                assert forced is True, name
                assert owner == migrator_role, name

            connection.execute(
                text(
                    "INSERT INTO organizations (id, name, slug) "
                    "VALUES (:id, :name, :slug)"
                ),
                [
                    {
                        "id": organization_a,
                        "name": f"RLS A {suffix}",
                        "slug": f"rls-a-{suffix}",
                    },
                    {
                        "id": organization_b,
                        "name": f"RLS B {suffix}",
                        "slug": f"rls-b-{suffix}",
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
                        "email": f"rls-a-{suffix}@example.test",
                        "display_name": "RLS User A",
                    },
                    {
                        "id": user_b,
                        "email": f"rls-b-{suffix}@example.test",
                        "display_name": "RLS User B",
                    },
                ],
            )
            connection.execute(
                text(
                    "INSERT INTO roles "
                    "(id, organization_id, name, description, is_system) "
                    "VALUES (:id, :organization_id, 'owner', 'RLS test owner', true)"
                ),
                [
                    {"id": role_a, "organization_id": organization_a},
                    {"id": role_b, "organization_id": organization_b},
                ],
            )
            connection.execute(
                text(
                    "INSERT INTO memberships (id, organization_id, user_id, role_id) "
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

        # RLS-protected rows for each tenant are seeded in separate transactions.
        # Transaction-local tenant context must not switch from A to B in one tx.
        with migrator_engine.begin() as connection:
            _set_context(connection, organization_a, user_a)
            connection.execute(
                text(
                    "INSERT INTO infrastructure_assets "
                    "(id, organization_id, name, asset_type) "
                    "VALUES (:id, :organization_id, 'RLS asset A', 'server')"
                ),
                {"id": asset_a, "organization_id": organization_a},
            )
            connection.execute(
                text(
                    "INSERT INTO audit_events "
                    "(id, organization_id, actor_user_id, event_type) "
                    "VALUES (:id, :organization_id, :actor_user_id, 'rls.test.a')"
                ),
                {
                    "id": event_a,
                    "organization_id": organization_a,
                    "actor_user_id": user_a,
                },
            )

        with migrator_engine.begin() as connection:
            _set_context(connection, organization_b, user_b)
            connection.execute(
                text(
                    "INSERT INTO infrastructure_assets "
                    "(id, organization_id, name, asset_type) "
                    "VALUES (:id, :organization_id, 'RLS asset B', 'server')"
                ),
                {"id": asset_b, "organization_id": organization_b},
            )
            connection.execute(
                text(
                    "INSERT INTO audit_events "
                    "(id, organization_id, actor_user_id, event_type) "
                    "VALUES (:id, :organization_id, :actor_user_id, 'rls.test.b')"
                ),
                {
                    "id": event_b,
                    "organization_id": organization_b,
                    "actor_user_id": user_b,
                },
            )

        with runtime_engine.connect() as connection:
            # Missing context is default-deny for reads and writes.
            with connection.begin():
                assert connection.scalar(text("SELECT current_user")) == runtime_role
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM infrastructure_assets")
                    )
                    == 0
                )
                assert connection.scalar(text("SELECT count(*) FROM audit_events")) == 0
                with pytest.raises(DBAPIError) as denied_without_context:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                "INSERT INTO infrastructure_assets "
                                "(id, organization_id, name, asset_type) "
                                "VALUES (:id, :organization_id, 'No context', 'server')"
                            ),
                            {"id": uuid4(), "organization_id": organization_a},
                        )
                assert _sqlstate(denied_without_context.value) == "42501"

            # User A sees only A. Cross-tenant writes are rejected even when
            # the target row exists and user B is a valid member of B.
            with connection.begin():
                _set_context(connection, organization_a, user_a)
                assert connection.scalars(
                    text("SELECT id FROM infrastructure_assets ORDER BY id")
                ).all() == [asset_a]
                assert connection.scalars(
                    text("SELECT id FROM audit_events ORDER BY id")
                ).all() == [event_a]

                with pytest.raises(DBAPIError) as denied_cross_insert:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                "INSERT INTO infrastructure_assets "
                                "(id, organization_id, name, asset_type) "
                                "VALUES (:id, :organization_id, 'Cross tenant', "
                                "'server')"
                            ),
                            {"id": uuid4(), "organization_id": organization_b},
                        )
                assert _sqlstate(denied_cross_insert.value) == "42501"

                with pytest.raises(DBAPIError) as denied_cross_update:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                "UPDATE infrastructure_assets "
                                "SET organization_id = :organization_b "
                                "WHERE id = :asset_a"
                            ),
                            {
                                "organization_b": organization_b,
                                "asset_a": asset_a,
                            },
                        )
                assert _sqlstate(denied_cross_update.value) == "42501"

                hidden_asset_delete = connection.execute(
                    text("DELETE FROM infrastructure_assets WHERE id = :asset_b"),
                    {"asset_b": asset_b},
                )
                assert hidden_asset_delete.rowcount == 0

                with pytest.raises(DBAPIError) as denied_audit_insert:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                "INSERT INTO audit_events "
                                "(id, organization_id, actor_user_id, event_type) "
                                "VALUES (:id, :organization_id, :actor_user_id, "
                                "'cross.tenant')"
                            ),
                            {
                                "id": uuid4(),
                                "organization_id": organization_b,
                                "actor_user_id": user_b,
                            },
                        )
                assert _sqlstate(denied_audit_insert.value) == "42501"

                hidden_audit_delete = connection.execute(
                    text("DELETE FROM audit_events WHERE id = :event_b"),
                    {"event_b": event_b},
                )
                assert hidden_audit_delete.rowcount == 0

                # Audit history remains append-only even for a valid active
                # tenant member. The PostgreSQL trigger, not RLS invisibility,
                # must reject both mutations with SQLSTATE 55000.
                with pytest.raises(DBAPIError) as denied_audit_update:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                "UPDATE audit_events SET event_type = "
                                "'rls.tampered' WHERE id = :event_id"
                            ),
                            {"event_id": event_a},
                        )
                assert _sqlstate(denied_audit_update.value) == "55000"

                with pytest.raises(DBAPIError) as denied_audit_delete:
                    with connection.begin_nested():
                        connection.execute(
                            text("DELETE FROM audit_events WHERE id = :event_id"),
                            {"event_id": event_a},
                        )
                assert _sqlstate(denied_audit_delete.value) == "55000"
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM audit_events WHERE id = :event_id"),
                        {"event_id": event_a},
                    )
                    == 1
                )

                # TRUNCATE bypasses row-level policies. The runtime role must
                # lack this table privilege so it cannot erase audit history.
                with pytest.raises(DBAPIError) as denied_runtime_truncate:
                    with connection.begin_nested():
                        connection.execute(text("TRUNCATE TABLE audit_events"))
                assert _sqlstate(denied_runtime_truncate.value) == "42501"
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM audit_events WHERE id = :event_id"),
                        {"event_id": event_a},
                    )
                    == 1
                )

                # The production helper must not switch tenant or actor identity
                # inside this transaction. A failed switch must leave A intact.
                with pytest.raises(TenantContextConflictError):
                    _set_context(connection, organization_b, user_b)
                with pytest.raises(TenantContextConflictError):
                    _set_context(connection, organization_b, None)
                with pytest.raises(TenantContextConflictError):
                    _set_context(connection, organization_a, user_b)

                _set_context(connection, organization_a, None)
                assert connection.scalar(
                    text("SELECT current_setting('app.current_user_id', true)")
                ) == str(user_a)
                assert connection.scalars(
                    text("SELECT id FROM infrastructure_assets")
                ).all() == [asset_a]

            # A valid tenant ID alone is insufficient: user A is not a member of B.
            with connection.begin():
                _set_context(connection, organization_b, user_a)
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM infrastructure_assets")
                    )
                    == 0
                )
                assert connection.scalar(text("SELECT count(*) FROM audit_events")) == 0

            # A fresh transaction may establish tenant B with its active member.
            with connection.begin():
                _set_context(connection, organization_b, user_b)
                assert connection.scalars(
                    text("SELECT id FROM infrastructure_assets")
                ).all() == [asset_b]
                assert connection.scalars(
                    text("SELECT id FROM audit_events")
                ).all() == [event_b]

            # SET LOCAL / set_config(..., true) must not leak through a
            # pooled runtime connection into the next request transaction.
            with connection.begin():
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM infrastructure_assets")
                    )
                    == 0
                )
                assert connection.scalar(text("SELECT count(*) FROM audit_events")) == 0

        # Run owner TRUNCATE after the runtime transaction closes; TRUNCATE
        # requests ACCESS EXCLUSIVE and would wait on the runtime table locks.
        # The migration owner has TRUNCATE privilege, but the
        # statement-level append-only trigger must still reject it.
        with migrator_engine.connect() as owner_connection:
            with owner_connection.begin():
                _set_context(owner_connection, organization_a, user_a)
                with pytest.raises(DBAPIError) as denied_owner_truncate:
                    with owner_connection.begin_nested():
                        owner_connection.execute(text("TRUNCATE TABLE audit_events"))
                assert _sqlstate(denied_owner_truncate.value) == "55000"
                assert (
                    owner_connection.scalar(
                        text("SELECT count(*) FROM audit_events WHERE id = :event_id"),
                        {"event_id": event_a},
                    )
                    == 1
                )

        def _assert_context_denied(label: str) -> None:
            """Inactive identities and deleted tenants must fail closed."""
            with runtime_engine.begin() as connection:
                _set_context(connection, organization_a, user_a)
                assert (
                    connection.scalar(
                        text("SELECT count(*) FROM infrastructure_assets")
                    )
                    == 0
                )
                assert connection.scalar(text("SELECT count(*) FROM audit_events")) == 0
                with pytest.raises(DBAPIError) as denied_write:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                "INSERT INTO infrastructure_assets "
                                "(id, organization_id, name, asset_type) "
                                "VALUES (:id, :organization_id, :name, 'server')"
                            ),
                            {
                                "id": uuid4(),
                                "organization_id": organization_a,
                                "name": f"Denied {label}",
                            },
                        )
                assert _sqlstate(denied_write.value) == "42501"

                # An invalid identity/tenant must not mutate rows that it can no
                # longer read. Check both UPDATE and DELETE on both RLS tables.
                hidden_asset_update = connection.execute(
                    text(
                        "UPDATE infrastructure_assets SET name = :name "
                        "WHERE id = :asset_id"
                    ),
                    {"name": f"Blocked update {label}", "asset_id": asset_a},
                )
                assert hidden_asset_update.rowcount == 0

                hidden_asset_delete = connection.execute(
                    text("DELETE FROM infrastructure_assets WHERE id = :asset_id"),
                    {"asset_id": asset_a},
                )
                assert hidden_asset_delete.rowcount == 0

                hidden_audit_update = connection.execute(
                    text(
                        "UPDATE audit_events SET event_type = 'rls.blocked' "
                        "WHERE id = :event_id"
                    ),
                    {"event_id": event_a},
                )
                assert hidden_audit_update.rowcount == 0

                hidden_audit_delete = connection.execute(
                    text("DELETE FROM audit_events WHERE id = :event_id"),
                    {"event_id": event_a},
                )
                assert hidden_audit_delete.rowcount == 0

        # RLS must deny access after a global user suspension.
        with migrator_engine.begin() as connection:
            connection.execute(
                text("UPDATE users SET is_active = false WHERE id = :user_id"),
                {"user_id": user_a},
            )
        _assert_context_denied("inactive user")

        # A soft-deleted user is denied even while the membership row remains.
        with migrator_engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE users SET is_active = true, deleted_at = CURRENT_TIMESTAMP "
                    "WHERE id = :user_id"
                ),
                {"user_id": user_a},
            )
        _assert_context_denied("deleted user")

        # The database policy mirrors the API's existing soft-delete boundary.
        with migrator_engine.begin() as connection:
            connection.execute(
                text("UPDATE users SET deleted_at = NULL WHERE id = :user_id"),
                {"user_id": user_a},
            )
            connection.execute(
                text(
                    "UPDATE organizations SET deleted_at = CURRENT_TIMESTAMP "
                    "WHERE id = :organization_id"
                ),
                {"organization_id": organization_a},
            )
        _assert_context_denied("deleted organization")
    finally:
        runtime_engine.dispose()
        migrator_engine.dispose()


def test_agent_token_lookup_context_is_immutable_until_cleared() -> None:
    """The runtime role cannot switch a non-empty agent lookup digest in one transaction."""
    runtime_url = os.environ.get("DATABASE_URL")
    assert runtime_url, "DATABASE_URL must use the non-superuser runtime role."

    runtime_role = os.getenv("EII_RUNTIME_ROLE", "eii_runtime")
    runtime_engine = create_engine(
        runtime_url,
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
    )
    try:
        with Session(runtime_engine) as db:
            with db.begin():
                assert db.scalar(text("SELECT current_user")) == runtime_role

                digest_a = "a" * 64
                digest_b = "b" * 64
                set_current_agent_token_hash(db, digest_a)
                set_current_agent_token_hash(db, digest_a)

                with pytest.raises(TenantContextConflictError):
                    set_current_agent_token_hash(db, digest_b)

                assert (
                    db.scalar(
                        text(
                            "SELECT current_setting("
                            "'app.current_agent_token_hash', true)"
                        )
                    )
                    == digest_a
                )

                # Explicit clearing is required by authenticate_agent_credential
                # after its indexed lookup; a fresh digest may then be established.
                set_current_agent_token_hash(db, None)
                assert (
                    db.scalar(
                        text(
                            "SELECT NULLIF(current_setting("
                            "'app.current_agent_token_hash', true), '')"
                        )
                    )
                    is None
                )
                set_current_agent_token_hash(db, digest_b)
                assert (
                    db.scalar(
                        text(
                            "SELECT current_setting("
                            "'app.current_agent_token_hash', true)"
                        )
                    )
                    == digest_b
                )
                set_current_agent_token_hash(db, None)

            with db.begin():
                assert (
                    db.scalar(
                        text(
                            "SELECT NULLIF(current_setting("
                            "'app.current_agent_token_hash', true), '')"
                        )
                    )
                    is None
                )
    finally:
        runtime_engine.dispose()


def test_tenant_context_rollback_savepoint_and_pool_reuse() -> None:
    """A rejected context switch must not poison rollback, savepoints or pool reuse."""
    runtime_url = os.environ.get("DATABASE_URL")
    assert runtime_url, "DATABASE_URL must use the non-superuser runtime role."

    runtime_role = os.getenv("EII_RUNTIME_ROLE", "eii_runtime")
    runtime_engine = create_engine(
        runtime_url,
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
    )
    organization_a = uuid4()
    organization_b = uuid4()
    user_a = uuid4()
    user_b = uuid4()

    context_query = text(
        "SELECT "
        "NULLIF(current_setting('app.current_organization_id', true), ''), "
        "NULLIF(current_setting('app.current_user_id', true), '')"
    )

    try:
        with Session(runtime_engine) as db:
            db.begin()
            backend_pid = db.scalar(text("SELECT pg_backend_pid()"))
            assert db.scalar(text("SELECT current_user")) == runtime_role

            set_current_organization(db, organization_a, user_a)

            # A rejected switch inside a savepoint must leave the parent
            # transaction's established tenant/actor context untouched.
            savepoint = db.begin_nested()
            with pytest.raises(TenantContextConflictError):
                set_current_organization(db, organization_b, user_b)
            savepoint.rollback()
            assert db.execute(context_query).one() == (
                str(organization_a),
                str(user_a),
            )

            # Simulate the request aborting after the conflict. Rolling back
            # the full transaction must clear both transaction-local GUCs.
            with pytest.raises(TenantContextConflictError):
                set_current_organization(db, organization_b, user_b)
            db.rollback()

            db.begin()
            assert db.execute(context_query).one() == (None, None)
            set_current_organization(db, organization_b, user_b)
            assert db.execute(context_query).one() == (
                str(organization_b),
                str(user_b),
            )
            db.commit()

        # The pool has exactly one slot and no concurrent checkout. Matching
        # backend PIDs proves this new Session reused the same PostgreSQL
        # connection after the previous Session was closed.
        with Session(runtime_engine) as pooled_db:
            with pooled_db.begin():
                assert pooled_db.scalar(text("SELECT current_user")) == runtime_role
                assert pooled_db.scalar(text("SELECT pg_backend_pid()")) == backend_pid
                assert pooled_db.execute(context_query).one() == (None, None)

                set_current_organization(pooled_db, organization_a, user_a)
                assert pooled_db.execute(context_query).one() == (
                    str(organization_a),
                    str(user_a),
                )
    finally:
        runtime_engine.dispose()
