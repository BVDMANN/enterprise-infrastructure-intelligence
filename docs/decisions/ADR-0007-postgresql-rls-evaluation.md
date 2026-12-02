# ADR-0007 — PostgreSQL Row-Level Security evaluation prototype

- **Status:** Accepted for partial application-table enforcement; the authenticated DB trust boundary and full tenant-table rollout remain pending.
- **Date:** 2026-11-27.
- **Related:** ADR-0005, ADR-0006, P1-A1 identity, P1-A3 RBAC, P1-A5 audit trail.

## Context

The API already applies authenticated-session and organization-scoped RBAC checks.
PostgreSQL also enforces tenant consistency for memberships through a composite
foreign key, and audit events are tenant-attributed and append-only. These controls
do not constitute PostgreSQL Row-Level Security.

On the historical `main` baseline at `d949c845704e5b56654eb6228d9729d02866715c`,
`docker-compose.yml` defaults `POSTGRES_USER` to `eii` and builds both API and
Worker `DATABASE_URL` values from that same account. The official PostgreSQL
image creates `POSTGRES_USER` as a database superuser, which bypasses RLS.
This statement describes that main baseline; it is not the current Compose
configuration on candidate PR #122, which introduces separate bootstrap,
runtime and migrator services. The candidate split is still not sufficient for
production isolation: its runtime role retains broad DML grants/default
privileges and the RLS policies still trust caller-settable GUCs (see the
candidate-state section below).

## Evaluation scope

This proposal adds an isolated CI-only proof of PostgreSQL mechanics:

- A temporary schema with one tenant-keyed table; no application table or Alembic
  migration is modified.
- Separate temporary NOLOGIN, NOSUPERUSER, NOBYPASSRLS owner and runtime roles.
- ENABLE ROW LEVEL SECURITY plus FORCE ROW LEVEL SECURITY.
- A transaction-local app.current_organization_id setting used by both USING and
  WITH CHECK policies.
- Default-deny reads without a tenant context; tenant-specific reads; rejection
  of cross-tenant INSERT and UPDATE; and hidden cross-tenant DELETE.
- Verification that the table owner is also subject to FORCE ROW LEVEL SECURITY.
- Reuse of one pooled connection to verify SET LOCAL and the tenant setting do not
  leak into the next transaction.
- Cleanup of the temporary schema and roles in the ephemeral CI database.

The prototype is run by the dedicated PostgreSQL RLS evaluation job. It is not
part of the application's runtime path.

## Security limitations

A custom PostgreSQL setting is caller-settable by any database role allowed to
execute set_config for that setting. Therefore this prototype proves policy
mechanics and protects against omitted tenant predicates only when the application
sets context correctly; it does not make a compromised runtime role or arbitrary
SQL injection safe.

Before production adoption, a separate accepted ADR and implementation must:

1. Separate the migration/schema-owner role from a non-superuser application role
   with NOBYPASSRLS and least-privilege table grants.
2. Derive tenant context only after validating the authenticated user and active
   membership, and set it transaction-locally before any tenant-scoped query.
3. Define safe behavior for users belonging to multiple organizations, platform
   operations, support access, migrations, workers, scheduled tasks and connectors.
4. Test missing context, cross-tenant SELECT/INSERT/UPDATE/DELETE, role ownership,
   privilege escalation, rollback, connection-pool reuse and background jobs.
5. Keep application-layer authorization; RLS is an additional control, not its
   replacement.

## Phase 1 partial application rollout (2026-11-28)

The following subsection is a historical snapshot of migration 0009 immediately
after its introduction. Subsequent migrations 0010 and 0011 extend RLS coverage;
the current candidate state is summarized separately below.

Migration `0009_application_table_rls` enables and forces RLS on exactly two
real application tables:

- `infrastructure_assets`
- `audit_events`

The policy requires both transaction-local settings:
`app.current_organization_id` and `app.current_user_id`. It checks that the
organization is not soft-deleted and that the context user has an existing
membership plus an active, non-deleted user record. Missing or mismatched
context is default-deny. The API sets context only after
session resolution and organization RBAC; the audit writer binds it to the
validated actor. The inventory service preserves the authenticated user
context. Context uses `set_config(..., true)` so it is cleared at transaction
end, including on pooled connection reuse.

The PostgreSQL integration test runs against the actual `eii_runtime` login
and migrated application tables. It checks table ownership, ENABLE/FORCE RLS,
missing-context denial, tenant A/B isolation, membership mismatch, cross-tenant
INSERT/UPDATE denial, hidden cross-tenant DELETE, and transaction cleanup. It also
verifies that inactive/deleted users and soft-deleted organizations cannot SELECT,
INSERT, UPDATE, or DELETE rows from either protected table.

This is deliberately a partial rollout. `organizations`, `users`,
`memberships`, `roles`, `role_permissions`, and `invitations` are not yet
protected by RLS; their existing application-layer session/RBAC checks remain
in force. Background workers and future collectors must establish an explicit
validated tenant/user context before accessing the two protected tables.

A custom PostgreSQL GUC is settable by the connected runtime role. Therefore
this rollout protects against omitted tenant predicates when the application
context setter is used correctly, but it is not a boundary against arbitrary
SQL execution, SQL injection, or a compromised runtime credential. Keep
parameterized SQL, application authorization, least-privilege grants, and
independent security review. Do not describe this as complete database-level
tenant isolation.

## Decision boundary

Migration 0009 itself enables RLS only on `infrastructure_assets` and
`audit_events`. Migrations 0010 and 0011 subsequently add RLS to
`infrastructure_metrics` and `infrastructure_agent_credentials`, respectively.
The identity/session/invitation tables remain outside these RLS policies.
This migration-level distinction must not be confused with the current
candidate-wide table coverage or with a complete authenticated DB trust boundary.

Full database-level tenant isolation remains open pending authenticated context,
the SQLAlchemy transaction/pool integration, least-privilege runtime grants,
worker/collector context where real persistence is introduced, and independent
PostgreSQL/security assessment.


## Candidate configuration and RLS state at PR #122 HEAD — 2026-12-02

This section records the exact candidate tree `a733c1d92e0b88d5d27923189fbb412e6d2114c7`
used by the current P1-A8 review. It does not describe the current `main`
branch and does not constitute a production security approval.

### Compose database roles

At this candidate HEAD:

- `db-bootstrap` provisions the roles; the bootstrap administrator remains the only superuser.
- The one-shot `migrate` service receives `MIGRATION_DATABASE_URL` for `eii_migrator`.
- The long-running API and Worker receive `DATABASE_URL` for the non-superuser `eii_runtime`; they do not receive `MIGRATION_DATABASE_URL`.
- The current Worker task source contains only `eii.healthcheck` and performs no database DML. A future persistence task must justify its own table/operation needs rather than inheriting an assumed requirement from the shared role.

This corrects the historical main-baseline statement in the Context section. On `main`
at `d949c845704e5b56654eb6228d9729d02866715c`, the separate bootstrap/migrator
services are absent and API/Worker still use `${POSTGRES_USER:-eii}`. The role split
described here is candidate-only and is not integrated into `main`.

### RLS coverage at candidate #122

Across migrations 0009–0011, RLS is enabled and forced on four tables:

1. `audit_events` and `infrastructure_assets` — migration 0009.
2. `infrastructure_metrics` — migration 0010.
3. `infrastructure_agent_credentials` — migration 0011.

The identity/session/invitation tables (`organizations`, `users`, `memberships`,
`roles`, `permissions`, `role_permissions`, `auth_sessions` and
`invitations`) are not protected by these application RLS policies.

### Remaining security limitations

The candidate bootstrap script grants `eii_runtime` SELECT/INSERT/UPDATE/DELETE
on all existing public tables and repeats broad DML through default privileges
for future tables. It also grants broad sequence privileges. These grants exceed
the observed Worker needs and the source-level API write set; they are not a
least-privilege approval.

The RLS policies continue to read caller-settable transaction-local GUCs:
`app.current_organization_id`, `app.current_user_id` and, for agent lookup,
`app.current_agent_token_hash`. A SQL statement executed directly as
`eii_runtime` can call `set_config` and forge those values. The separate
non-superuser role therefore does not yet provide an authenticated DB-side
tenant trust boundary.

**Decision:** keep this ADR's partial RLS evaluation accepted as a limited
defense-in-depth step only. Do not describe candidate #122 as production-ready
tenant isolation. Before any grant/default-privilege change, require an approved
table/column/operation matrix and explicit owner approval. Production acceptance
also requires an authenticated DB context (for example HMAC verification in a
carefully scoped `SECURITY DEFINER` function), atomic SQLAlchemy transaction
integration, real-table forged-GUC negative tests, valid user/agent flows,
rollback/savepoint/pool/revocation/rotation tests, migration
upgrade/downgrade/re-upgrade, exact-head green CI and independent
PostgreSQL/security review.
