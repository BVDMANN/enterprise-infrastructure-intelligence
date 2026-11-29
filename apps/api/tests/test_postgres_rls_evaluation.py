"""Isolated PostgreSQL Row-Level Security evaluation prototype.

This test does not modify the application's Alembic schema. It creates a
temporary schema and two temporary non-login roles in the dedicated CI
database, then removes them. It evaluates PostgreSQL mechanics only; it is
not evidence that production application traffic is protected by RLS.
"""

from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

pytestmark = pytest.mark.skipif(
    os.getenv("EII_POSTGRES_RLS_EVALUATION") != "1",
    reason="Requires the isolated PostgreSQL RLS evaluation CI job.",
)


def test_rls_is_fail_closed_tenant_scoped_and_transaction_local() -> None:
    """Verify RLS policies with non-owner, non-superuser database roles."""
    database_url = os.environ.get("DATABASE_URL")
    assert database_url, "DATABASE_URL must target the ephemeral PostgreSQL service."

    engine = create_engine(
        database_url,
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
    )
    suffix = uuid4().hex
    schema = f"eii_rls_{suffix}"
    owner_role = f"eii_rls_owner_{suffix}"
    runtime_role = f"eii_rls_runtime_{suffix}"
    tenant_a = str(uuid4())
    tenant_b = str(uuid4())
    table = f'"{schema}".tenant_records'

    try:
        with engine.connect() as connection:
            with connection.begin():
                connection.exec_driver_sql(
                    f'CREATE ROLE "{owner_role}" NOLOGIN NOSUPERUSER NOBYPASSRLS'
                )
                connection.exec_driver_sql(
                    f'CREATE ROLE "{runtime_role}" NOLOGIN NOSUPERUSER NOBYPASSRLS'
                )
                connection.exec_driver_sql(
                    f'CREATE SCHEMA "{schema}" AUTHORIZATION "{owner_role}"'
                )
                connection.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                connection.exec_driver_sql(
                    f"CREATE TABLE {table} ("
                    "organization_id uuid NOT NULL, payload text NOT NULL)"
                )
                connection.execute(
                    text(
                        f"INSERT INTO {table} (organization_id, payload) "
                        "VALUES (:tenant_id, :payload)"
                    ),
                    [
                        {"tenant_id": tenant_a, "payload": "tenant-a"},
                        {"tenant_id": tenant_b, "payload": "tenant-b"},
                    ],
                )
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"
                )
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"
                )
                connection.exec_driver_sql(
                    f"""
                    CREATE POLICY tenant_isolation ON {table}
                    USING (
                        organization_id =
                        NULLIF(
                            current_setting('app.current_organization_id', true),
                            ''
                        )::uuid
                    )
                    WITH CHECK (
                        organization_id =
                        NULLIF(
                            current_setting('app.current_organization_id', true),
                            ''
                        )::uuid
                    )
                    """
                )
                connection.exec_driver_sql("RESET ROLE")
                connection.exec_driver_sql(
                    f'GRANT USAGE ON SCHEMA "{schema}" TO "{runtime_role}"'
                )
                connection.exec_driver_sql(
                    f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} "
                    f'TO "{runtime_role}"'
                )

                for role in (owner_role, runtime_role):
                    attributes = connection.execute(
                        text(
                            "SELECT rolsuper, rolbypassrls FROM pg_roles "
                            "WHERE rolname = :role"
                        ),
                        {"role": role},
                    ).one()
                    assert attributes[0] is False
                    assert attributes[1] is False

                table_owner = connection.scalar(
                    text(
                        "SELECT tableowner FROM pg_tables "
                        "WHERE schemaname = :schema AND tablename = 'tenant_records'"
                    ),
                    {"schema": schema},
                )
                assert table_owner == owner_role

            # FORCE ROW LEVEL SECURITY also subjects the non-superuser owner.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                assert connection.scalar(text("SELECT current_user")) == owner_role
                assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0
                connection.execute(
                    text(
                        "SELECT set_config("
                        "'app.current_organization_id', :tenant_id, true)"
                    ),
                    {"tenant_id": tenant_a},
                )
                owner_rows = connection.scalars(
                    text(f"SELECT payload FROM {table} ORDER BY payload")
                ).all()
                assert owner_rows == ["tenant-a"]

            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                assert connection.scalar(text("SELECT current_user")) == runtime_role
                assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0

                connection.execute(
                    text(
                        "SELECT set_config("
                        "'app.current_organization_id', :tenant_id, true)"
                    ),
                    {"tenant_id": tenant_a},
                )
                tenant_a_rows = connection.scalars(
                    text(f"SELECT payload FROM {table} ORDER BY payload")
                ).all()
                assert tenant_a_rows == ["tenant-a"]

                with pytest.raises(DBAPIError) as denied_insert:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                f"INSERT INTO {table} (organization_id, payload) "
                                "VALUES (:tenant_id, 'cross-tenant-insert')"
                            ),
                            {"tenant_id": tenant_b},
                        )
                insert_sqlstate = getattr(
                    denied_insert.value.orig, "sqlstate", None
                ) or getattr(denied_insert.value.orig, "pgcode", None)
                assert insert_sqlstate == "42501"

                with pytest.raises(DBAPIError) as denied_update:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                f"UPDATE {table} SET organization_id = :tenant_id "
                                "WHERE payload = 'tenant-a'"
                            ),
                            {"tenant_id": tenant_b},
                        )
                update_sqlstate = getattr(
                    denied_update.value.orig, "sqlstate", None
                ) or getattr(denied_update.value.orig, "pgcode", None)
                assert update_sqlstate == "42501"

                hidden_delete = connection.execute(
                    text(f"DELETE FROM {table} WHERE payload = 'tenant-b'")
                )
                assert hidden_delete.rowcount == 0

                connection.execute(
                    text(
                        f"INSERT INTO {table} (organization_id, payload) "
                        "VALUES (:tenant_id, 'tenant-a-inserted')"
                    ),
                    {"tenant_id": tenant_a},
                )

                connection.execute(
                    text(
                        "SELECT set_config("
                        "'app.current_organization_id', :tenant_id, true)"
                    ),
                    {"tenant_id": tenant_b},
                )
                tenant_b_rows = connection.scalars(
                    text(f"SELECT payload FROM {table} ORDER BY payload")
                ).all()
                assert tenant_b_rows == ["tenant-b"]
                connection.execute(
                    text(
                        f"INSERT INTO {table} (organization_id, payload) "
                        "VALUES (:tenant_id, 'tenant-b-inserted')"
                    ),
                    {"tenant_id": tenant_b},
                )

            # Reuse the same pooled connection: SET LOCAL and the tenant GUC
            # must not leak into the next transaction.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                context = connection.scalar(
                    text(
                        "SELECT NULLIF("
                        "current_setting('app.current_organization_id', true), '')"
                    )
                )
                assert context is None
                assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0

    finally:
        try:
            with engine.begin() as cleanup:
                cleanup.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
                cleanup.exec_driver_sql(f'DROP ROLE IF EXISTS "{runtime_role}"')
                cleanup.exec_driver_sql(f'DROP ROLE IF EXISTS "{owner_role}"')
        finally:
            engine.dispose()


def test_trusted_transaction_context_rejects_caller_settable_guc_forgery() -> None:
    """A GUC alone cannot select a tenant without a DB-validated transaction lock."""
    import hashlib
    import hmac
    from datetime import datetime, timedelta, timezone

    database_url = os.environ.get("DATABASE_URL")
    assert database_url, "DATABASE_URL must target the ephemeral PostgreSQL service."

    engine = create_engine(
        database_url,
        pool_size=2,
        max_overflow=0,
        pool_pre_ping=True,
    )
    suffix = uuid4().hex
    schema = f"eii_trusted_rls_{suffix}"
    owner_role = f"eii_trusted_owner_{suffix}"
    runtime_role = f"eii_trusted_runtime_{suffix}"

    organization_a = uuid4()
    organization_b = uuid4()
    organization_deleted = uuid4()
    user_a = uuid4()
    user_b = uuid4()
    user_inactive_membership = uuid4()
    user_inactive = uuid4()
    user_deleted = uuid4()
    user_deleted_organization = uuid4()
    token_a = f"eii-test-session-a-{suffix}"
    token_b = f"eii-test-session-b-{suffix}"
    token_c = f"eii-test-session-c-{suffix}"
    expired_token = f"eii-test-session-expired-{suffix}"
    revoked_token = f"eii-test-session-revoked-{suffix}"
    inactive_membership_token = f"eii-test-session-inactive-membership-{suffix}"
    inactive_user_token = f"eii-test-session-inactive-user-{suffix}"
    deleted_user_token = f"eii-test-session-deleted-user-{suffix}"
    deleted_organization_token = f"eii-test-session-deleted-organization-{suffix}"
    now = datetime.now(timezone.utc)

    def token_hash(token: str) -> bytes:
        return hashlib.sha256(token.encode("utf-8")).digest()

    def sqlstate(error: DBAPIError) -> str | None:
        return getattr(error.orig, "sqlstate", None) or getattr(
            error.orig, "pgcode", None
        )

    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public"
            )
            connection.exec_driver_sql(
                f'CREATE ROLE "{owner_role}" NOLOGIN NOSUPERUSER NOBYPASSRLS'
            )
            connection.exec_driver_sql(
                f'CREATE ROLE "{runtime_role}" NOLOGIN NOSUPERUSER NOBYPASSRLS'
            )
            connection.exec_driver_sql(
                f'CREATE SCHEMA "{schema}" AUTHORIZATION "{owner_role}"'
            )
            connection.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')

            connection.exec_driver_sql(
                f"""
                CREATE TABLE "{schema}".context_keys (
                    singleton boolean PRIMARY KEY CHECK (singleton),
                    secret bytea NOT NULL
                )
                """
            )
            connection.exec_driver_sql(
                f"""
                INSERT INTO "{schema}".context_keys (singleton, secret)
                VALUES (true, public.gen_random_bytes(32))
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE TABLE "{schema}".organizations (
                    id uuid PRIMARY KEY,
                    deleted_at timestamptz
                )
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE TABLE "{schema}".users (
                    id uuid PRIMARY KEY,
                    is_active boolean NOT NULL,
                    deleted_at timestamptz
                )
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE TABLE "{schema}".memberships (
                    organization_id uuid NOT NULL,
                    user_id uuid NOT NULL,
                    is_active boolean NOT NULL,
                    PRIMARY KEY (organization_id, user_id)
                )
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE TABLE "{schema}".sessions (
                    token_hash bytea PRIMARY KEY,
                    organization_id uuid NOT NULL,
                    user_id uuid NOT NULL,
                    expires_at timestamptz NOT NULL,
                    revoked_at timestamptz
                )
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE TABLE "{schema}".tenant_records (
                    organization_id uuid NOT NULL,
                    payload text NOT NULL
                )
                """
            )
            connection.execute(
                text(
                    f'INSERT INTO "{schema}".organizations (id, deleted_at) '
                    "VALUES (:org_a, NULL), (:org_b, NULL), "
                    "(:org_deleted, :deleted)"
                ),
                {
                    "org_a": organization_a,
                    "org_b": organization_b,
                    "org_deleted": organization_deleted,
                    "deleted": now,
                },
            )
            connection.execute(
                text(
                    f'INSERT INTO "{schema}".users (id, is_active, deleted_at) '
                    "VALUES "
                    "(:user_a, true, NULL), (:user_b, true, NULL), "
                    "(:user_inactive_membership, true, NULL), "
                    "(:user_inactive, false, NULL), "
                    "(:user_deleted, true, :deleted), "
                    "(:user_deleted_organization, true, NULL)"
                ),
                {
                    "user_a": user_a,
                    "user_b": user_b,
                    "user_inactive_membership": user_inactive_membership,
                    "user_inactive": user_inactive,
                    "user_deleted": user_deleted,
                    "user_deleted_organization": user_deleted_organization,
                    "deleted": now,
                },
            )
            connection.execute(
                text(
                    f'INSERT INTO "{schema}".memberships '
                    "(organization_id, user_id, is_active) "
                    "VALUES "
                    "(:org_a, :user_a, true), (:org_b, :user_b, true), "
                    "(:org_a, :user_inactive_membership, false), "
                    "(:org_a, :user_inactive, true), "
                    "(:org_a, :user_deleted, true), "
                    "(:org_deleted, :user_deleted_organization, true)"
                ),
                {
                    "org_a": organization_a,
                    "user_a": user_a,
                    "org_b": organization_b,
                    "user_b": user_b,
                    "user_inactive_membership": user_inactive_membership,
                    "user_inactive": user_inactive,
                    "user_deleted": user_deleted,
                    "org_deleted": organization_deleted,
                    "user_deleted_organization": user_deleted_organization,
                },
            )
            connection.execute(
                text(
                    f'INSERT INTO "{schema}".sessions '
                    "(token_hash, organization_id, user_id, expires_at, revoked_at) "
                    "VALUES "
                    "(:hash_a, :org_a, :user_a, :future, NULL), "
                    "(:hash_b, :org_b, :user_b, :future, NULL), "
                    "(:hash_c, :org_b, :user_b, :future, NULL), "
                    "(:hash_expired, :org_a, :user_a, :past, NULL), "
                    "(:hash_revoked, :org_a, :user_a, :future, :revoked), "
                    "(:hash_inactive_membership, :org_a, :user_inactive_membership, :future, NULL), "
                    "(:hash_inactive_user, :org_a, :user_inactive, :future, NULL), "
                    "(:hash_deleted_user, :org_a, :user_deleted, :future, NULL), "
                    "(:hash_deleted_organization, :org_deleted, :user_deleted_organization, :future, NULL)"
                ),
                {
                    "hash_a": token_hash(token_a),
                    "hash_b": token_hash(token_b),
                    "hash_c": token_hash(token_c),
                    "hash_expired": token_hash(expired_token),
                    "hash_revoked": token_hash(revoked_token),
                    "hash_inactive_membership": token_hash(inactive_membership_token),
                    "hash_inactive_user": token_hash(inactive_user_token),
                    "hash_deleted_user": token_hash(deleted_user_token),
                    "hash_deleted_organization": token_hash(deleted_organization_token),
                    "org_a": organization_a,
                    "org_deleted": organization_deleted,
                    "user_inactive_membership": user_inactive_membership,
                    "user_inactive": user_inactive,
                    "user_deleted": user_deleted,
                    "user_deleted_organization": user_deleted_organization,
                    "user_a": user_a,
                    "org_b": organization_b,
                    "user_b": user_b,
                    "future": now + timedelta(hours=1),
                    "past": now - timedelta(minutes=1),
                    "revoked": now,
                },
            )
            connection.execute(
                text(
                    f'INSERT INTO "{schema}".tenant_records '
                    "(organization_id, payload) "
                    "VALUES (:org_a, 'tenant-a'), (:org_b, 'tenant-b')"
                ),
                {"org_a": organization_a, "org_b": organization_b},
            )

            # The private HMAC key never leaves this ephemeral database. The
            # runtime role receives EXECUTE on narrow functions, not table access.
            connection.exec_driver_sql(
                f"""
                CREATE FUNCTION "{schema}".trusted_context_valid(
                    p_organization_id uuid,
                    p_user_id uuid
                ) RETURNS boolean
                LANGUAGE plpgsql
                SECURITY DEFINER
                SET search_path = pg_catalog
                AS $function$
                DECLARE
                    v_secret bytea;
                    v_mac bytea;
                    v_high bigint;
                    v_low bigint;
                    v_high_oid bigint;
                    v_low_oid bigint;
                BEGIN
                    IF p_organization_id IS NULL OR p_user_id IS NULL THEN
                        RETURN false;
                    END IF;

                    SELECT secret INTO v_secret
                    FROM "{schema}".context_keys
                    WHERE singleton = true;
                    IF v_secret IS NULL THEN
                        RETURN false;
                    END IF;

                    v_mac := public.hmac(
                        pg_catalog.convert_to(
                            p_organization_id::text || ':' ||
                            p_user_id::text || ':' ||
                            pg_catalog.pg_backend_pid()::text || ':' ||
                            pg_catalog.pg_current_xact_id()::text,
                            'UTF8'
                        ),
                        v_secret,
                        'sha256'
                    );
                    v_high :=
                        pg_catalog.get_byte(v_mac, 0)::bigint * 16777216 +
                        pg_catalog.get_byte(v_mac, 1)::bigint * 65536 +
                        pg_catalog.get_byte(v_mac, 2)::bigint * 256 +
                        pg_catalog.get_byte(v_mac, 3)::bigint;
                    v_low :=
                        pg_catalog.get_byte(v_mac, 4)::bigint * 16777216 +
                        pg_catalog.get_byte(v_mac, 5)::bigint * 65536 +
                        pg_catalog.get_byte(v_mac, 6)::bigint * 256 +
                        pg_catalog.get_byte(v_mac, 7)::bigint;
                    IF v_high >= 2147483648 THEN
                        v_high := v_high - 4294967296;
                    END IF;
                    IF v_low >= 2147483648 THEN
                        v_low := v_low - 4294967296;
                    END IF;
                    v_high_oid := CASE
                        WHEN v_high < 0 THEN v_high + 4294967296
                        ELSE v_high
                    END;
                    v_low_oid := CASE
                        WHEN v_low < 0 THEN v_low + 4294967296
                        ELSE v_low
                    END;

                    RETURN EXISTS (
                        SELECT 1
                        FROM pg_catalog.pg_locks AS lock_row
                        WHERE lock_row.locktype = 'advisory'
                          AND lock_row.pid = pg_catalog.pg_backend_pid()
                          AND lock_row.granted
                          AND lock_row.objsubid = 2
                          AND lock_row.classid::bigint = v_high_oid
                          AND lock_row.objid::bigint = v_low_oid
                    );
                END
                $function$
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE FUNCTION "{schema}".set_tenant_context(
                    p_session_token text
                ) RETURNS void
                LANGUAGE plpgsql
                SECURITY DEFINER
                SET search_path = pg_catalog
                AS $function$
                DECLARE
                    v_organization_id uuid;
                    v_user_id uuid;
                    v_secret bytea;
                    v_mac bytea;
                    v_high bigint;
                    v_low bigint;
                    v_marker_mac bytea;
                    v_marker_high numeric;
                    v_marker_low numeric;
                    v_marker_key numeric;
                    v_context_marker_present boolean;
                    v_current_organization_id text;
                    v_current_user_id text;
                BEGIN
                    SELECT session_row.organization_id, session_row.user_id
                    INTO v_organization_id, v_user_id
                    FROM "{schema}".sessions AS session_row
                    JOIN "{schema}".organizations AS organization_row
                      ON organization_row.id = session_row.organization_id
                     AND organization_row.deleted_at IS NULL
                    JOIN "{schema}".users AS user_row
                      ON user_row.id = session_row.user_id
                     AND user_row.is_active
                     AND user_row.deleted_at IS NULL
                    JOIN "{schema}".memberships AS membership_row
                      ON membership_row.organization_id =
                         session_row.organization_id
                     AND membership_row.user_id = session_row.user_id
                     AND membership_row.is_active
                    WHERE session_row.token_hash = public.digest(
                        pg_catalog.convert_to(p_session_token, 'UTF8'),
                        'sha256'
                    )
                      AND session_row.revoked_at IS NULL
                      AND session_row.expires_at > pg_catalog.clock_timestamp()
                    FOR SHARE OF
                        session_row, organization_row, user_row, membership_row;

                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'invalid or inactive tenant session'
                            USING ERRCODE = '28000';
                    END IF;

                    -- Pin the private key row for the lifetime of this transaction.
                    -- A privileged UPDATE-based rotation must wait until this
                    -- tenant context is no longer active.
                    SELECT secret INTO v_secret
                    FROM "{schema}".context_keys
                    WHERE singleton = true
                    FOR SHARE;
                    IF v_secret IS NULL THEN
                        RAISE EXCEPTION 'trusted context key is unavailable'
                            USING ERRCODE = '55000';
                    END IF;

                    -- Domain-separated HMAC marker: unlike a PID-only key, this
                    -- cannot be pre-acquired by runtime before the function call.
                    -- The transaction ID makes any observed key stale at commit.
                    v_marker_mac := public.hmac(
                        pg_catalog.convert_to(
                            'tenant-context-marker:' ||
                            pg_catalog.pg_backend_pid()::text || ':' ||
                            pg_catalog.pg_current_xact_id()::text,
                            'UTF8'
                        ),
                        v_secret,
                        'sha256'
                    );
                    v_marker_high :=
                        pg_catalog.get_byte(v_marker_mac, 0)::numeric * 16777216 +
                        pg_catalog.get_byte(v_marker_mac, 1)::numeric * 65536 +
                        pg_catalog.get_byte(v_marker_mac, 2)::numeric * 256 +
                        pg_catalog.get_byte(v_marker_mac, 3)::numeric;
                    v_marker_low :=
                        pg_catalog.get_byte(v_marker_mac, 4)::numeric * 16777216 +
                        pg_catalog.get_byte(v_marker_mac, 5)::numeric * 65536 +
                        pg_catalog.get_byte(v_marker_mac, 6)::numeric * 256 +
                        pg_catalog.get_byte(v_marker_mac, 7)::numeric;
                    v_marker_key :=
                        v_marker_high * 4294967296 + v_marker_low;
                    IF v_marker_key >= 9223372036854775808 THEN
                        v_marker_key := v_marker_key - 18446744073709551616;
                    END IF;

                    SELECT EXISTS (
                        SELECT 1
                        FROM pg_catalog.pg_locks AS lock_row
                        WHERE lock_row.locktype = 'advisory'
                          AND lock_row.pid = pg_catalog.pg_backend_pid()
                          AND lock_row.granted
                          AND lock_row.objsubid = 1
                          AND lock_row.classid::bigint = v_marker_high
                          AND lock_row.objid::bigint = v_marker_low
                    )
                    INTO v_context_marker_present;

                    IF v_context_marker_present THEN
                        v_current_organization_id := NULLIF(
                            pg_catalog.current_setting(
                                'app.current_organization_id', true
                            ),
                            ''
                        );
                        v_current_user_id := NULLIF(
                            pg_catalog.current_setting('app.current_user_id', true),
                            ''
                        );

                        -- Repeating the same validated identity is idempotent.
                        -- Any changed/cleared/forged GUC or different valid token
                        -- fails closed and cannot replace the first context.
                        IF v_current_organization_id IS DISTINCT FROM
                               v_organization_id::text
                           OR v_current_user_id IS DISTINCT FROM v_user_id::text
                           OR NOT "{schema}".trusted_context_valid(
                               v_organization_id, v_user_id
                           )
                        THEN
                            RAISE EXCEPTION
                                'tenant context is already fixed for this transaction'
                                USING ERRCODE = '25000';
                        END IF;
                        RETURN;
                    END IF;

                    -- A conflicting marker is an availability failure, not a
                    -- reason to block an API transaction indefinitely.
                    IF NOT pg_catalog.pg_try_advisory_xact_lock(
                        v_marker_key::bigint
                    ) THEN
                        RAISE EXCEPTION
                            'tenant context marker is locked by another backend'
                            USING ERRCODE = '55P03';
                    END IF;

                    v_mac := public.hmac(
                        pg_catalog.convert_to(
                            v_organization_id::text || ':' ||
                            v_user_id::text || ':' ||
                            pg_catalog.pg_backend_pid()::text || ':' ||
                            pg_catalog.pg_current_xact_id()::text,
                            'UTF8'
                        ),
                        v_secret,
                        'sha256'
                    );
                    v_high :=
                        pg_catalog.get_byte(v_mac, 0)::bigint * 16777216 +
                        pg_catalog.get_byte(v_mac, 1)::bigint * 65536 +
                        pg_catalog.get_byte(v_mac, 2)::bigint * 256 +
                        pg_catalog.get_byte(v_mac, 3)::bigint;
                    v_low :=
                        pg_catalog.get_byte(v_mac, 4)::bigint * 16777216 +
                        pg_catalog.get_byte(v_mac, 5)::bigint * 65536 +
                        pg_catalog.get_byte(v_mac, 6)::bigint * 256 +
                        pg_catalog.get_byte(v_mac, 7)::bigint;
                    IF v_high >= 2147483648 THEN
                        v_high := v_high - 4294967296;
                    END IF;
                    IF v_low >= 2147483648 THEN
                        v_low := v_low - 4294967296;
                    END IF;

                    PERFORM pg_catalog.pg_advisory_xact_lock(
                        v_high::integer,
                        v_low::integer
                    );
                    PERFORM pg_catalog.set_config(
                        'app.current_organization_id',
                        v_organization_id::text,
                        true
                    );
                    PERFORM pg_catalog.set_config(
                        'app.current_user_id',
                        v_user_id::text,
                        true
                    );
                END
                $function$
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE FUNCTION "{schema}".current_organization_id()
                RETURNS uuid
                LANGUAGE plpgsql
                SECURITY DEFINER
                SET search_path = pg_catalog
                AS $function$
                DECLARE
                    v_organization_id uuid;
                    v_user_id uuid;
                BEGIN
                    v_organization_id := NULLIF(
                        pg_catalog.current_setting(
                            'app.current_organization_id', true
                        ),
                        ''
                    )::uuid;
                    v_user_id := NULLIF(
                        pg_catalog.current_setting('app.current_user_id', true),
                        ''
                    )::uuid;
                    IF "{schema}".trusted_context_valid(
                        v_organization_id, v_user_id
                    ) THEN
                        RETURN v_organization_id;
                    END IF;
                    RETURN NULL;
                EXCEPTION
                    WHEN invalid_text_representation THEN
                        RETURN NULL;
                END
                $function$
                """
            )
            connection.exec_driver_sql(
                f"""
                CREATE FUNCTION "{schema}".current_user_id()
                RETURNS uuid
                LANGUAGE plpgsql
                SECURITY DEFINER
                SET search_path = pg_catalog
                AS $function$
                DECLARE
                    v_organization_id uuid;
                    v_user_id uuid;
                BEGIN
                    v_organization_id := NULLIF(
                        pg_catalog.current_setting(
                            'app.current_organization_id', true
                        ),
                        ''
                    )::uuid;
                    v_user_id := NULLIF(
                        pg_catalog.current_setting('app.current_user_id', true),
                        ''
                    )::uuid;
                    IF "{schema}".trusted_context_valid(
                        v_organization_id, v_user_id
                    ) THEN
                        RETURN v_user_id;
                    END IF;
                    RETURN NULL;
                EXCEPTION
                    WHEN invalid_text_representation THEN
                        RETURN NULL;
                END
                $function$
                """
            )
            connection.exec_driver_sql(
                f'ALTER TABLE "{schema}".tenant_records ' "ENABLE ROW LEVEL SECURITY"
            )
            connection.exec_driver_sql(
                f'ALTER TABLE "{schema}".tenant_records ' "FORCE ROW LEVEL SECURITY"
            )
            connection.exec_driver_sql(
                f"""
                CREATE POLICY trusted_tenant_isolation
                ON "{schema}".tenant_records
                USING (
                    organization_id = "{schema}".current_organization_id()
                )
                WITH CHECK (
                    organization_id = "{schema}".current_organization_id()
                )
                """
            )
            connection.exec_driver_sql("RESET ROLE")
            connection.exec_driver_sql(
                f'GRANT USAGE ON SCHEMA "{schema}" TO "{runtime_role}"'
            )
            connection.exec_driver_sql(
                f"GRANT SELECT, INSERT, UPDATE, DELETE "
                f'ON "{schema}".tenant_records TO "{runtime_role}"'
            )
            connection.exec_driver_sql(
                f'REVOKE ALL ON ALL TABLES IN SCHEMA "{schema}" FROM PUBLIC'
            )
            for signature in (
                f'"{schema}".trusted_context_valid(uuid, uuid)',
                f'"{schema}".set_tenant_context(text)',
                f'"{schema}".current_organization_id()',
                f'"{schema}".current_user_id()',
            ):
                connection.exec_driver_sql(
                    f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC"
                )
            connection.exec_driver_sql(
                f'GRANT EXECUTE ON FUNCTION "{schema}".set_tenant_context(text) '
                f'TO "{runtime_role}"'
            )
            connection.exec_driver_sql(
                f'GRANT EXECUTE ON FUNCTION "{schema}".current_organization_id() '
                f'TO "{runtime_role}"'
            )
            connection.exec_driver_sql(
                f'GRANT EXECUTE ON FUNCTION "{schema}".current_user_id() '
                f'TO "{runtime_role}"'
            )

            flags = connection.execute(
                text(
                    "SELECT rolsuper, rolbypassrls FROM pg_catalog.pg_roles "
                    "WHERE rolname = :role"
                ),
                {"role": runtime_role},
            ).one()
            assert flags.rolsuper is False
            assert flags.rolbypassrls is False

            # The runtime role must not inherit or assume the function owner.
            owner_membership = connection.scalar(
                text(
                    "SELECT pg_catalog.pg_has_role("
                    "CAST(:member_role AS name), CAST(:target_role AS name), "
                    "'MEMBER')"
                ),
                {"member_role": runtime_role, "target_role": owner_role},
            )
            assert owner_membership is False

        with engine.connect() as connection:
            # A caller can set arbitrary custom GUCs, but without the private
            # transaction lock the policy remains default-deny.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(
                        "SELECT pg_catalog.set_config("
                        "'app.current_organization_id', :org, true), "
                        "pg_catalog.set_config('app.current_user_id', :user, true)"
                    ),
                    {"org": str(organization_b), "user": str(user_b)},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )

                with pytest.raises(DBAPIError) as denied_private_read:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT secret FROM "{schema}".context_keys')
                        )
                assert sqlstate(denied_private_read.value) == "42501"

                with pytest.raises(DBAPIError) as denied_private_session_read:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT token_hash FROM "{schema}".sessions')
                        )
                assert sqlstate(denied_private_session_read.value) == "42501"

                with pytest.raises(DBAPIError) as denied_internal_helper:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                f'SELECT "{schema}".trusted_context_valid('
                                ":organization_id, :user_id)"
                            ),
                            {
                                "organization_id": organization_a,
                                "user_id": user_a,
                            },
                        )
                assert sqlstate(denied_internal_helper.value) == "42501"

            # The test harness derives the private marker as the function owner,
            # then lets a runtime backend simulate contention on that exact key.
            marker_key: int
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                backend_pid = connection.scalar(
                    text("SELECT pg_catalog.pg_backend_pid()")
                )
                transaction_id = connection.scalar(
                    text("SELECT pg_catalog.pg_current_xact_id()::text")
                )

                with engine.connect() as lock_holder:
                    with lock_holder.begin():
                        lock_holder.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                        secret = bytes(
                            lock_holder.scalar(
                                text(
                                    f'SELECT secret FROM "{schema}".context_keys '
                                    "WHERE singleton = true"
                                )
                            )
                        )
                        marker_key = int.from_bytes(
                            hmac.new(
                                secret,
                                (
                                    f"tenant-context-marker:{backend_pid}:"
                                    f"{transaction_id}"
                                ).encode("utf-8"),
                                hashlib.sha256,
                            ).digest()[:8],
                            "big",
                            signed=True,
                        )
                        lock_holder.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                        lock_holder.execute(
                            text("SELECT pg_catalog.pg_advisory_lock(:key)"),
                            {"key": marker_key},
                        )
                        try:
                            with pytest.raises(DBAPIError) as denied_marker:
                                with connection.begin_nested():
                                    connection.execute(
                                        text(
                                            f'SELECT "{schema}".set_tenant_context(:token)'
                                        ),
                                        {"token": token_a},
                                    )
                            assert sqlstate(denied_marker.value) == "55P03"
                        finally:
                            assert (
                                lock_holder.scalar(
                                    text("SELECT pg_catalog.pg_advisory_unlock(:key)"),
                                    {"key": marker_key},
                                )
                                is True
                            )

                # Once the competing lock is released, the same transaction
                # establishes its context normally.
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                assert str(
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                ) == str(organization_a)

            # A key observed in pg_locks is stale after commit. Holding it in a
            # later transaction must not block the same backend's new tenant.
            with engine.connect() as stale_lock_holder:
                with stale_lock_holder.begin():
                    stale_lock_holder.exec_driver_sql(
                        f'SET LOCAL ROLE "{runtime_role}"'
                    )
                    stale_lock_holder.execute(
                        text("SELECT pg_catalog.pg_advisory_lock(:key)"),
                        {"key": marker_key},
                    )
                    try:
                        with connection.begin():
                            connection.exec_driver_sql(
                                f'SET LOCAL ROLE "{runtime_role}"'
                            )
                            connection.execute(
                                text(f'SELECT "{schema}".set_tenant_context(:token)'),
                                {"token": token_b},
                            )
                            assert (
                                connection.scalar(
                                    text(f'SELECT "{schema}".current_organization_id()')
                                )
                                == organization_b
                            )
                    finally:
                        assert (
                            stale_lock_holder.scalar(
                                text("SELECT pg_catalog.pg_advisory_unlock(:key)"),
                                {"key": marker_key},
                            )
                            is True
                        )

            # A transaction pins the private context key until it completes.
            # Rotation cannot change marker/identity derivation underneath tenant A.
            rotation_secret = hashlib.sha256(
                f"rotated-context-key:{suffix}".encode("utf-8")
            ).digest()
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                connection.execute(
                    text(
                        f'INSERT INTO "{schema}".tenant_records '
                        "(organization_id, payload) "
                        "VALUES (:organization_id, 'key-rotation-a')"
                    ),
                    {"organization_id": organization_a},
                )

                with engine.connect() as rotation_connection:
                    with rotation_connection.begin():
                        rotation_connection.exec_driver_sql(
                            f'SET LOCAL ROLE "{owner_role}"'
                        )
                        rotation_connection.exec_driver_sql(
                            "SET LOCAL lock_timeout = '100ms'"
                        )
                        with pytest.raises(DBAPIError) as denied_key_rotation:
                            with rotation_connection.begin_nested():
                                rotation_connection.execute(
                                    text(
                                        f'UPDATE "{schema}".context_keys '
                                        "SET secret = :secret WHERE singleton = true"
                                    ),
                                    {"secret": rotation_secret},
                                )
                        assert sqlstate(denied_key_rotation.value) == "55P03"

                with pytest.raises(DBAPIError) as denied_key_switch:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_b},
                        )
                assert sqlstate(denied_key_switch.value) == "25000"
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_a
                )

            # Once A commits, rotation may replace the key. A later transaction
            # can establish B using the new key, but A and B never share a tx.
            with engine.begin() as rotation_connection:
                rotation_connection.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                rotation_connection.execute(
                    text(
                        f'UPDATE "{schema}".context_keys '
                        "SET secret = :secret WHERE singleton = true"
                    ),
                    {"secret": rotation_secret},
                )

            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_b},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_b
                )
                connection.execute(
                    text(
                        f'INSERT INTO "{schema}".tenant_records '
                        "(organization_id, payload) "
                        "VALUES (:organization_id, 'key-rotation-b')"
                    ),
                    {"organization_id": organization_b},
                )

            with engine.connect() as verification:
                assert (
                    verification.scalar(
                        text(
                            f'SELECT count(*) FROM "{schema}".tenant_records '
                            "WHERE payload = 'key-rotation-a' "
                            "AND organization_id = :organization_id"
                        ),
                        {"organization_id": organization_a},
                    )
                    == 1
                )
                assert (
                    verification.scalar(
                        text(
                            f'SELECT count(*) FROM "{schema}".tenant_records '
                            "WHERE payload = 'key-rotation-b' "
                            "AND organization_id = :organization_id"
                        ),
                        {"organization_id": organization_b},
                    )
                    == 1
                )
                verification.execute(
                    text(
                        f'DELETE FROM "{schema}".tenant_records '
                        "WHERE payload IN ('key-rotation-a', 'key-rotation-b')"
                    )
                )
                verification.commit()

            # Releasing a savepoint preserves a context established inside it.
            # A later tenant switch must still be rejected by the outer transaction.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                with connection.begin_nested():
                    connection.execute(
                        text(f'SELECT "{schema}".set_tenant_context(:token)'),
                        {"token": token_a},
                    )

                with pytest.raises(DBAPIError) as denied_released_savepoint_switch:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_b},
                        )
                assert sqlstate(denied_released_savepoint_switch.value) == "25000"
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_a
                )

            # Rolling back the savepoint that first established A also rolls
            # back its SET LOCAL values, transaction locks, and tenant writes.
            # The outer transaction may then establish B; no A write survives.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                savepoint = connection.begin_nested()
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                connection.execute(
                    text(
                        f'INSERT INTO "{schema}".tenant_records '
                        "(organization_id, payload) "
                        "VALUES (:organization_id, 'savepoint-rollback-a')"
                    ),
                    {"organization_id": organization_a},
                )
                savepoint.rollback()

                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_b},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_b
                )
                connection.execute(
                    text(
                        f'INSERT INTO "{schema}".tenant_records '
                        "(organization_id, payload) "
                        "VALUES (:organization_id, 'savepoint-rollback-b')"
                    ),
                    {"organization_id": organization_b},
                )

            # Verify with the database owner connection after the outer commit:
            # the rolled-back A write is absent and the subsequent B write exists.
            with engine.connect() as verification:
                assert (
                    verification.scalar(
                        text(
                            f'SELECT count(*) FROM "{schema}".tenant_records '
                            "WHERE payload = 'savepoint-rollback-a'"
                        )
                    )
                    == 0
                )
                assert (
                    verification.scalar(
                        text(
                            f'SELECT count(*) FROM "{schema}".tenant_records '
                            "WHERE payload = 'savepoint-rollback-b'"
                        )
                    )
                    == 1
                )
                # Keep the shared fixture's later tenant-b baseline unchanged.
                verification.execute(
                    text(
                        f'DELETE FROM "{schema}".tenant_records '
                        "WHERE payload = 'savepoint-rollback-b'"
                    )
                )
                verification.commit()

            # A validated session creates a lock scoped to this backend and
            # transaction. Changing either GUC cannot retarget that lock.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                assert str(
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                ) == str(organization_a)
                assert str(
                    connection.scalar(text(f'SELECT "{schema}".current_user_id()'))
                ) == str(user_a)
                assert connection.scalars(
                    text(
                        f'SELECT payload FROM "{schema}".tenant_records '
                        "ORDER BY payload"
                    )
                ).all() == ["tenant-a"]

                connection.execute(
                    text(
                        "SELECT pg_catalog.set_config("
                        "'app.current_organization_id', :org, true), "
                        "pg_catalog.set_config('app.current_user_id', :user, true)"
                    ),
                    {"org": str(organization_b), "user": str(user_b)},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )
                with pytest.raises(DBAPIError) as denied_cross_tenant_insert:
                    with connection.begin_nested():
                        connection.execute(
                            text(
                                f'INSERT INTO "{schema}".tenant_records '
                                "(organization_id, payload) "
                                "VALUES (:org, 'forged-tenant-b')"
                            ),
                            {"org": organization_b},
                        )
                assert sqlstate(denied_cross_tenant_insert.value) == "42501"

                # Restoring the original, validated identity restores only A.
                connection.execute(
                    text(
                        "SELECT pg_catalog.set_config("
                        "'app.current_organization_id', :org, true), "
                        "pg_catalog.set_config('app.current_user_id', :user, true)"
                    ),
                    {"org": str(organization_a), "user": str(user_a)},
                )
                assert connection.scalars(
                    text(
                        f'SELECT payload FROM "{schema}".tenant_records '
                        "ORDER BY payload"
                    )
                ).all() == ["tenant-a"]

            # Transaction-level locks and SET LOCAL values do not survive commit.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(
                        "SELECT pg_catalog.set_config("
                        "'app.current_organization_id', :org, true), "
                        "pg_catalog.set_config('app.current_user_id', :user, true)"
                    ),
                    {"org": str(organization_a), "user": str(user_a)},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )

            # Expired and revoked sessions cannot mint a context lock.
            for token in (
                expired_token,
                revoked_token,
                inactive_membership_token,
                inactive_user_token,
                deleted_user_token,
                deleted_organization_token,
            ):
                with connection.begin():
                    connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                    with pytest.raises(DBAPIError) as denied_session:
                        with connection.begin_nested():
                            connection.execute(
                                text(f'SELECT "{schema}".set_tenant_context(:token)'),
                                {"token": token},
                            )
                    assert sqlstate(denied_session.value) == "28000"
                    connection.execute(
                        text(
                            "SELECT pg_catalog.set_config("
                            "'app.current_organization_id', :org, true), "
                            "pg_catalog.set_config('app.current_user_id', :user, true)"
                        ),
                        {"org": str(organization_a), "user": str(user_a)},
                    )
                    assert (
                        connection.scalar(
                            text(f'SELECT count(*) FROM "{schema}".tenant_records')
                        )
                        == 0
                    )

            # A second backend cannot reuse the first backend's valid context.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 1
                )
                with engine.connect() as second_connection:
                    with second_connection.begin():
                        second_connection.exec_driver_sql(
                            f'SET LOCAL ROLE "{runtime_role}"'
                        )
                        second_connection.execute(
                            text(
                                "SELECT pg_catalog.set_config("
                                "'app.current_organization_id', :org, true), "
                                "pg_catalog.set_config('app.current_user_id', :user, true)"
                            ),
                            {"org": str(organization_a), "user": str(user_a)},
                        )
                        assert (
                            second_connection.scalar(
                                text(f'SELECT "{schema}".current_organization_id()')
                            )
                            is None
                        )
                        assert (
                            second_connection.scalar(
                                text(f'SELECT count(*) FROM "{schema}".tenant_records')
                            )
                            == 0
                        )

            # A transaction is bound to its first validated tenant context.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_a
                )

                # A -> B must fail without replacing A.
                with pytest.raises(DBAPIError) as denied_context_switch:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_b},
                        )
                assert sqlstate(denied_context_switch.value) == "25000"
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_a
                )
                assert connection.scalars(
                    text(
                        f'SELECT payload FROM "{schema}".tenant_records '
                        "ORDER BY payload"
                    )
                ).all() == ["tenant-a"]

                # A -> B -> A is safe: B is rejected and the same A token is
                # idempotent; no second identity lock is acquired.
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_a
                )

                # A caller-settable GUC cannot be used to switch to B by then
                # presenting B's otherwise valid token.
                connection.execute(
                    text(
                        "SELECT pg_catalog.set_config("
                        "'app.current_organization_id', :org, true), "
                        "pg_catalog.set_config('app.current_user_id', :user, true)"
                    ),
                    {"org": str(organization_b), "user": str(user_b)},
                )
                with pytest.raises(DBAPIError) as denied_forged_switch:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_b},
                        )
                assert sqlstate(denied_forged_switch.value) == "25000"

                # Restoring the original GUC values restores only the original
                # validated context; it does not authorize tenant B.
                connection.execute(
                    text(
                        "SELECT pg_catalog.set_config("
                        "'app.current_organization_id', :org, true), "
                        "pg_catalog.set_config('app.current_user_id', :user, true)"
                    ),
                    {"org": str(organization_a), "user": str(user_a)},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_a
                )
                assert connection.scalars(
                    text(
                        f'SELECT payload FROM "{schema}".tenant_records '
                        "ORDER BY payload"
                    )
                ).all() == ["tenant-a"]

            # A rollback releases the marker lock; the same backend may then
            # establish a different context in its next transaction.
            rollback_transaction = connection.begin()
            connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
            connection.execute(
                text(f'SELECT "{schema}".set_tenant_context(:token)'),
                {"token": token_a},
            )
            assert (
                connection.scalar(text(f'SELECT "{schema}".current_organization_id()'))
                == organization_a
            )
            rollback_transaction.rollback()

            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_b},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_b
                )

            # A different valid session is authorized only for its own tenant.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_b},
                )
                assert connection.scalars(
                    text(
                        f'SELECT payload FROM "{schema}".tenant_records '
                        "ORDER BY payload"
                    )
                ).all() == ["tenant-b"]

            # Establishing a tenant context requires the FOR SHARE key pin.
            # PostgreSQL rejects that row lock in a strictly read-only tx.
            # The failure must be explicit and must not leave tenant GUCs set.
            with connection.begin():
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                with pytest.raises(DBAPIError) as denied_read_only_context:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_a},
                        )
                assert sqlstate(denied_read_only_context.value) == "25006"
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )
            # The tenant context pins every authorization row until transaction
            # end. Concurrent revocation/deactivation must not commit mid-context.
            authorization_updates = (
                (
                    f'UPDATE "{schema}".sessions '
                    "SET revoked_at = pg_catalog.clock_timestamp() "
                    "WHERE token_hash = :token_hash",
                    {"token_hash": token_hash(token_a)},
                ),
                (
                    f'UPDATE "{schema}".memberships '
                    "SET is_active = false "
                    "WHERE organization_id = :organization_id "
                    "AND user_id = :user_id",
                    {"organization_id": organization_a, "user_id": user_a},
                ),
                (
                    f'UPDATE "{schema}".users '
                    "SET is_active = false WHERE id = :user_id",
                    {"user_id": user_a},
                ),
                (
                    f'UPDATE "{schema}".organizations '
                    "SET deleted_at = pg_catalog.clock_timestamp() "
                    "WHERE id = :organization_id",
                    {"organization_id": organization_a},
                ),
            )
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                connection.execute(
                    text(f'SELECT "{schema}".set_tenant_context(:token)'),
                    {"token": token_a},
                )
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    == organization_a
                )

                with engine.connect() as revoker:
                    with revoker.begin():
                        revoker.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                        revoker.exec_driver_sql("SET LOCAL lock_timeout = '100ms'")
                        for statement, parameters in authorization_updates:
                            with pytest.raises(DBAPIError) as denied_update:
                                with revoker.begin_nested():
                                    revoker.execute(text(statement), parameters)
                            assert sqlstate(denied_update.value) == "55P03"

            # Once the context transaction commits, the same authorization
            # mutations can complete.
            with engine.begin() as revoker:
                revoker.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                for statement, parameters in authorization_updates:
                    result = revoker.execute(text(statement), parameters)
                    assert result.rowcount == 1

            # REPEATABLE READ keeps the snapshot taken before revocation.
            # A later SELECT ... FOR SHARE must fail with serialization_failure
            # rather than authorize from the stale session version.
            connection.execution_options(isolation_level="REPEATABLE READ")
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )

                with engine.connect() as revoker:
                    with revoker.begin():
                        revoker.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                        revoked = revoker.execute(
                            text(
                                f'UPDATE "{schema}".sessions '
                                "SET revoked_at = pg_catalog.clock_timestamp() "
                                "WHERE token_hash = :token_hash"
                            ),
                            {"token_hash": token_hash(token_c)},
                        )
                        assert revoked.rowcount == 1

                with pytest.raises(DBAPIError) as denied_stale_snapshot:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_c},
                        )
                assert sqlstate(denied_stale_snapshot.value) == "40001"
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )
            connection.execution_options(isolation_level="READ COMMITTED")

            # A fresh READ COMMITTED transaction sees the committed revocation.
            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                with pytest.raises(DBAPIError) as denied_after_repeatable_read_revoke:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_c},
                        )
                assert sqlstate(denied_after_repeatable_read_revoke.value) == "28000"
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )

            # If revocation owns the session row first, context establishment
            # waits (or fails closed on lock_timeout), then sees the revocation.
            with engine.connect() as revoker:
                with revoker.begin():
                    revoker.exec_driver_sql(f'SET LOCAL ROLE "{owner_role}"')
                    revoked = revoker.execute(
                        text(
                            f'UPDATE "{schema}".sessions '
                            "SET revoked_at = pg_catalog.clock_timestamp() "
                            "WHERE token_hash = :token_hash"
                        ),
                        {"token_hash": token_hash(token_b)},
                    )
                    assert revoked.rowcount == 1

                    with connection.begin():
                        connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                        connection.exec_driver_sql("SET LOCAL lock_timeout = '100ms'")
                        with pytest.raises(DBAPIError) as denied_inflight:
                            with connection.begin_nested():
                                connection.execute(
                                    text(
                                        f'SELECT "{schema}".set_tenant_context('
                                        ":token)"
                                    ),
                                    {"token": token_b},
                                )
                        assert sqlstate(denied_inflight.value) == "55P03"

            with connection.begin():
                connection.exec_driver_sql(f'SET LOCAL ROLE "{runtime_role}"')
                with pytest.raises(DBAPIError) as denied_after_revoke:
                    with connection.begin_nested():
                        connection.execute(
                            text(f'SELECT "{schema}".set_tenant_context(:token)'),
                            {"token": token_b},
                        )
                assert sqlstate(denied_after_revoke.value) == "28000"
                assert (
                    connection.scalar(
                        text(f'SELECT "{schema}".current_organization_id()')
                    )
                    is None
                )
                assert (
                    connection.scalar(
                        text(f'SELECT count(*) FROM "{schema}".tenant_records')
                    )
                    == 0
                )

    finally:
        try:
            with engine.begin() as cleanup:
                cleanup.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
                cleanup.exec_driver_sql(f'DROP ROLE IF EXISTS "{runtime_role}"')
                cleanup.exec_driver_sql(f'DROP ROLE IF EXISTS "{owner_role}"')
        finally:
            engine.dispose()
