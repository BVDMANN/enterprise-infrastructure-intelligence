# P1-A8 — direct tenant-GUC forgery characterization

## Status

**Known security gap reproduced; mitigation not implemented.**

The PostgreSQL application-table RLS prototype uses transaction-local custom settings for tenant and actor context. The application helper in `app.db.tenant_context` rejects a tenant or actor switch when called through the helper, but PostgreSQL custom GUCs can still be changed by arbitrary SQL executed with the runtime login.

This document and its companion integration test make that limitation executable and explicit. They do not make tenant isolation production-ready.

## Reproducible evidence

The PostgreSQL integration job runs:

```sh
python -m pytest \
  tests/test_postgres_rls_application_tables.py \
  tests/test_postgres_rls_guc_forgery_characterization.py -q
```

The characterization test:

1. creates two disposable organizations, active users, owner roles, memberships and RLS-protected infrastructure assets using the dedicated migrator connection;
2. connects with the non-superuser, non-`BYPASSRLS` runtime role;
3. establishes tenant A through the production Python helper and verifies that RLS exposes only A's asset;
4. executes raw SQL `set_config(..., true)` to replace both transaction-local tenant and actor GUCs with valid tenant B values;
5. verifies that the same runtime transaction can then read B's asset.

The test uses the disposable PostgreSQL database created by CI. It does not target a shared or production database and does not change roles, grants, policies, secrets or persistent infrastructure.

## How to interpret the result

**A passing characterization test means the weakness is reproduced. It is not a security pass.**

The helper-level immutability tests in the adjacent test module remain useful for preventing accidental context switching through application code. They do not protect against arbitrary SQL that calls `set_config` directly.

Keep this limitation visible in project status and security reviews. Do not describe the current GUC-based RLS prototype as a production trust boundary.

## Required follow-up when the DB-side HMAC boundary is implemented

Replace this characterization assertion with negative security assertions proving that:

- a runtime SQL caller cannot forge or replace tenant/actor context using raw `set_config`;
- only the narrowly scoped database validation path can establish a context, with its signing key unavailable to the runtime login;
- privileged functions have a non-login owner, a fixed safe `search_path`, narrowly granted `EXECUTE`, and no recursive RLS/privilege escalation path;
- the context is bound to the transaction and relevant identity/membership/credential state, including revocation races and replay handling;
- rollback, savepoints, read-only transactions, long transactions, key rotation and pooled connection reuse remain safe;
- positive and negative tests execute against the real application tables under the actual non-superuser runtime login.

The direct-GUC characterization test must then be inverted or replaced so CI proves that the same forgery attempt is rejected and cannot expose tenant B.

## Scope of this PR

This lot changes tests, the PostgreSQL CI invocation and this security note only. It does not implement HMAC functions, alter runtime application code, migrations, database roles/grants, RLS policies, secrets, deployments or data outside the ephemeral CI database.
