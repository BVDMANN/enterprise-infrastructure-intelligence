# P1-A8 — Runtime DML inventory (source inspection)

**Status:** source-level inventory for review. This is not an approved grant change, a runtime SQL trace, or a production security sign-off.

## Scope and exact source

Inspected the Phase 1 demo/API tree at PR [#122](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/122), exact HEAD `a733c1d92e0b88d5d27923189fbb412e6d2114c7`, including:

- API services: `organizations.py`, `identity.py`, `rbac.py`, `sessions.py`, `invitations.py`, `audit.py`, `infrastructure.py`, `infrastructure_metrics.py`, `agents.py`, `passwords.py`.
- API routers: `auth.py`, `organizations.py`, `invitations.py`, `infrastructure.py`, `agents.py`, `agent_ingestion.py`.
- Models: identity, RBAC, sessions, audit, infrastructure assets, metrics and agent credentials.
- Migrations `0006` and `0009`–`0012`.
- `apps/api/app/db/session.py`, `apps/api/app/db/tenant_context.py`, `infrastructure/postgres/bootstrap-roles.sql`.
- Worker `services/worker/app/celery_app.py` and `services/worker/app/tasks.py`.

The inventory describes SQLAlchemy operations visible in the API source at this exact tree. It does not claim to be a database query trace or to cover future code.

## Runtime role and transaction facts

- In the inspected Compose configuration, API and Worker use `eii_runtime`; the one-shot migration service uses `eii_migrator`; the bootstrap administrator is separate.
- `eii_runtime` is created as `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS`. These attributes do not make broad table grants least-privilege.
- `bootstrap-roles.sql` grants the runtime role `SELECT, INSERT, UPDATE, DELETE` on **all existing public tables**, plus the same DML on **future tables created by the migrator** through default privileges. It also grants broad sequence usage/select/update privileges.
- `apps/api/app/db/session.py:get_db()` yields a plain SQLAlchemy Session and closes it; there is no central transaction-bound authenticated tenant-context wrapper at this HEAD.
- The Worker currently has only the `eii.healthcheck` task. It returns worker liveness and performs no database reads or writes. Although Compose supplies the shared runtime database role, no Worker DML requirement is visible in the current task source.

## Observed API DML by table

All rows below require some `SELECT` access for current API paths unless noted. The write operations are observed application behavior, not a recommendation to grant them at table level.

| Table | Observed writes | RLS at #122 HEAD | Notes |
|---|---|---|---|
| `organizations` | `INSERT`; `UPDATE` name and soft-delete timestamp | No policy in migrations 0009–0011 | Organization creation is atomic with default roles, owner membership and audit event. Delete endpoint is soft-delete, not physical DELETE. |
| `users` | `INSERT` during password-mode invitation acceptance for a new user; `UPDATE` account `is_active` | No policy in migrations 0009–0011 | Authentication and identity paths read user records. The row contains `password_hash`; broad table SELECT exposes it to arbitrary SQL under the runtime role. |
| `memberships` | `INSERT`; `UPDATE` `role_id`; physical `DELETE` for membership removal | No policy in migrations 0009–0011 | Membership, active-user, owner-count and tenant authorization checks also read this table. |
| `roles` | `INSERT` for the four default organization roles | No policy in migrations 0009–0011 | Current HTTP router exposes role listing, not role create/update/delete. |
| `permissions` | `INSERT` for missing entries in the default permission catalogue | No policy in migrations 0009–0011 | Global named capability catalogue; also read during role/permission resolution. |
| `role_permissions` | `INSERT` for default role-to-permission links | No policy in migrations 0009–0011 | Read during RBAC permission resolution; no current API mutation endpoint. |
| `auth_sessions` | `INSERT`; `UPDATE` `revoked_at` | No policy in migrations 0009–0011 | Reads validate session and CSRF digests. Both `token_hash` and `csrf_token_hash` are stored as one-way digests but are still sensitive authentication material. |
| `invitations` | `INSERT`; `UPDATE` acceptance/revocation fields | No policy in migrations 0009–0011 | Reads resolve pending invitations. Only a token digest is stored; acceptance can also create a user and membership. |
| `audit_events` | `INSERT` and `SELECT` | RLS enabled and FORCE RLS; tenant/member policy | Migration 0006 installs triggers rejecting UPDATE, DELETE and TRUNCATE. Migration 0009 adds a `FOR ALL` tenant policy. |
| `infrastructure_assets` | `INSERT`; `UPDATE` metadata, `last_seen_at`, and soft-delete timestamp | RLS enabled and FORCE RLS; tenant/member policy | API deletion is soft-delete. Migration 0009's policy is `FOR ALL`; no database trigger in the inspected migrations forbids physical DELETE. With the broad runtime DELETE grant, physical deletion remains an unnecessary direct-SQL capability if a caller can satisfy/forge the raw GUC context. |
| `infrastructure_metrics` | `INSERT` and `SELECT` | RLS enabled and FORCE RLS; tenant/member policy | Migration 0010 adds triggers rejecting UPDATE, DELETE and TRUNCATE. Operator and agent ingestion both write samples. |
| `infrastructure_agent_credentials` | `INSERT`; `UPDATE` `revoked_at`; `SELECT` for management and token lookup | RLS enabled and FORCE RLS; separate member SELECT, token lookup SELECT, INSERT and UPDATE policies | Migration 0011 has no DELETE policy; its trigger makes identity fields immutable and revocation irreversible. `token_hash` is a high-entropy token digest but remains sensitive. |

The migration metadata table (`alembic_version`) belongs to the migration lifecycle, not the API request path. It should not be granted to the runtime role merely because it is a public table.

## RLS coverage and trust limitation

At this exact tree, the application migrations enable RLS on four tables only:

1. `audit_events` — migration 0009 (append-only triggers originate in 0006).
2. `infrastructure_assets` — migration 0009.
3. `infrastructure_metrics` — migration 0010.
4. `infrastructure_agent_credentials` — migration 0011.

The identity and session tables (`organizations`, `users`, `memberships`, `roles`, `permissions`, `role_permissions`, `auth_sessions`, `invitations`) are not protected by these RLS migrations.

The RLS policies use caller-settable transaction-local GUCs:
- `app.current_organization_id`
- `app.current_user_id`
- `app.current_agent_token_hash`

The API helper sets these values with `set_config(..., true)`, but the runtime database role can also execute direct SQL `set_config`. Therefore the current RLS predicates are not an authenticated database trust boundary. A SQL injection or other arbitrary SQL execution under `eii_runtime` can attempt to forge the tenant/user context. The agent token-lookup policy also trusts the raw digest GUC.

## Least-privilege implications

1. The current blanket runtime grants are broader than the observed application write set and broader than the RLS coverage. They expose identity/session/invitation rows without tenant RLS, including password/session/invitation digests.
2. The current Worker task has no database DML. Sharing the API runtime role does not create a demonstrated Worker need for those privileges. If future Worker tasks need persistence, define their DML separately and prefer a distinct Worker DB role.
3. The API soft-deletes infrastructure assets, but the database policy is `FOR ALL` and no hard-delete trigger is present. A future least-privilege design should not leave physical DELETE available merely because the HTTP route does not call it.
4. Audit events and metric samples have database append-only guards. Agent credentials have an UPDATE allow-list and no DELETE policy. These protections are useful but do not authenticate the tenant GUCs.
5. The current ORM paths read full model rows for authentication and token lookups. Column-level restrictions on `password_hash`, session digests, invitation digests and agent token digests require query/function/view changes; simply revoking columns without changing the ORM access paths would break legitimate flows.
6. Broad default privileges would automatically reintroduce DML on future tables. Any approved replacement must explicitly handle future objects, migration ownership and sequence privileges rather than only changing existing tables.

## Proposed next review artifact (not applied)

Before changing grants, produce a reviewed table/column/operation matrix for the exact API call paths and migration owner, then implement the DB-authenticated tenant context and adapt sensitive lookups. The target should be explicit per-table/per-operation privileges, no blanket runtime default DML, no runtime DDL, no runtime access to migration metadata, and a separate Worker role only if a real Worker persistence task is introduced.

**No grants, roles, default privileges, RLS policies, secrets or runtime code were changed for this inventory.** This document is a source review to support an explicit owner decision; it is not authorization to alter PostgreSQL permissions.


## Main branch baseline distinction (critical)

This inventory describes the **candidate PR #122 tree only**, exact HEAD `a733c1d92e0b88d5d27923189fbb412e6d2114c7`. The role separation described above is not present on current `main`.

At main HEAD `d949c845704e5b56654eb6228d9729d02866715c`, `docker-compose.yml`:
- defines the Postgres service with `POSTGRES_USER` defaulting to `eii`;
- builds the API and Worker `DATABASE_URL` from the same `${POSTGRES_USER:-eii}`;
- has no `db-bootstrap` service and no one-shot `migrate` service.

Thus, with the default environment, API and Worker use the bootstrap Postgres user on `main`. The `eii_runtime` / `eii_migrator` split exists on candidate #122 only and is **not integrated into main**. The DML table below is not evidence that the current main runtime has the candidate's restricted role; main's bootstrap-user connection path remains a Phase 0 / security release blocker.

No Compose, role, grant, default privilege, RLS policy, secret or application code was changed by this correction. The source inventory remains a review artifact only.
