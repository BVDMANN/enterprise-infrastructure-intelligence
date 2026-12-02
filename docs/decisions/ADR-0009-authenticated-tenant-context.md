# ADR-0009 — Authenticated PostgreSQL tenant context with HMAC

- **Status:** Proposed — HMAC verification is accepted as the preferred design direction; implementation and production adoption are not approved by this ADR alone.
- **Date:** 2026-12-02.
- **Decision owner:** EII project owner.
- **Related:** ADR-0005, ADR-0006, ADR-0007, ADR-0008, PR #112, PR #122, PR #124, PR #126.
- **Implementation baseline:** PR #122 exact HEAD `a733c1d92e0b88d5d27923189fbb412e6d2114c7`.

## 1. Context and current state

The application uses transaction-local PostgreSQL settings to carry organization, user, and agent lookup context into row-level security policies. PostgreSQL custom settings are not authentication: a database role that can execute arbitrary SQL can call `set_config` directly and replace those values.

The helper-level invariant delivered by PR #112 rejects a different organization or actor when the production Python helper is called more than once in one transaction. PR #124 adds agent-digest immutability and HTTP 409 mapping. These are useful application safeguards, but neither prevents arbitrary SQL executed under the runtime role from writing forged GUC values.

ADR-0007 remains a partial RLS rollout, not a complete database trust boundary. The source-level inventory in PR #126 is a review artifact; it is not a runtime query trace or an approved least-privilege grant matrix.

The integration baseline for the next implementation is the exact PR #122 tree above because it contains the linear application migration chain through `0012_metric_source`. PR #112 and #124 are separate, divergent branches. Their useful helper invariants may be ported deliberately, but those branches must not be merged or cherry-picked wholesale into the #122 line.

### Relationship to the earlier test-only ADR-0009 prototype chain

The earlier P1-A8 prototype chain carries a file named
`ADR-0009-trusted-postgres-tenant-context.md`. It is a **CI-only fixture
prototype**, not the production authenticated tenant/agent claim verifier.
Its PRs cover distinct test increments:

- #75: session-validated context and private HMAC key in an isolated schema.
- #76: inactive membership, disabled/deleted user and deleted organization.
- #77: runtime role membership, direct verifier EXECUTE and key-table privilege denials.
- #78 and #83: one trusted context per transaction, A→B/A→B→A, contention and advisory-lock marker semantics.
- #84: HMAC-derived marker, savepoint RELEASE/ROLLBACK behavior and non-blocking advisory-lock contention.
- #85: two-connection serialization of test-key rotation.
- #86: strict READ ONLY failure contract (SQLSTATE 25006).
- #94: context-first/revoke-first membership/session/organization/user row-lock behavior.
- #95: REPEATABLE READ revocation/snapshot behavior (SQLSTATE 40001).

The exact-head runs recorded on those PRs passed 10/10 jobs:
[#303](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46157321223),
[#304](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46162347462),
[#305](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46166479988),
[#306](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46177181935),
[#318](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46226727517),
[#324](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46234489455),
[#326](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46268165225),
[#327](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46281340506),
[#341](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46318097591),
and [#342](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46324055922).
No formal independent PostgreSQL review submission is recorded on these PRs.

These results are useful test evidence, but none of these PRs integrates the
trust boundary into the real API authentication flow, production SQLAlchemy
transaction lifecycle, application RLS policies or runtime grants. Their
branches are not safe integration bases: #84 is 132 ahead / 73 behind exact
#122; #85 is 135/73; #86 is 137/73; #94 is 141/73; and #95 is 143/73, all
with the same older merge base. Do not merge or cherry-pick the divergent
chain wholesale.

This ADR is the current design record for the integrated authenticated
HMAC context. On convergence, it **supersedes** the earlier prototype-only
ADR-0009; the two documents must not be merged as separate decisions with the
same ADR number. Reuse the prototype's positive/negative, savepoint, rotation,
READ ONLY and revocation scenarios as acceptance evidence, then implement
them against the real application tables and runtime role on exact #122.

## 2. Threat model and security boundary

### In scope

Prevent a SQL statement executed with the application runtime database role from forging another tenant, user, or agent context by writing PostgreSQL custom settings directly. RLS must accept a context only when its claims and authentication tag verify and the referenced membership or agent credential is still valid under the policy's database checks.

The mechanism must fail closed for absent, malformed, stale, incorrectly scoped, unknown-key, or invalid tags.

### Out of scope

This mechanism does **not** protect against compromise of the API process, its host, or any component that can read the API signing key. The API must possess signing capability to establish a legitimate context. It also does not protect against a compromised PostgreSQL bootstrap/superuser or database owner.

The mechanism supplements, and does not replace, application authentication, authorization, parameterized SQL, secure secret handling, monitoring, and independent review.

## 3. Decision

Use HMAC-SHA-256 authenticated context, verified inside PostgreSQL by narrowly scoped `SECURITY DEFINER` functions.

Use versioned key identifiers and strict domain separation:

- `tenant:v1` for organization/user context.
- `agent:v1` for agent credential context.

The signed message must use a canonical, unambiguous encoding. At minimum:

- Tenant claim: key identifier, canonical organization UUID, canonical user UUID, and the tenant domain/version.
- Agent claim: key identifier, canonical organization UUID, canonical credential/token digest, and the agent domain/version.

The implementation must define the exact byte-level encoding once and share test vectors between Python and PostgreSQL. Delimiter concatenation without an unambiguous encoding is not acceptable. UUIDs and SHA-256 digests must have one canonical textual/binary representation. The tag is the full 32-byte HMAC-SHA-256 result; any textual representation must be fixed-length lowercase hexadecimal.

A valid tenant tag binds both the organization and actor. A valid agent tag binds the organization and the credential digest. A tenant tag must never verify as an agent tag, or vice versa. A tag for claims A must not verify for claims B.

## 4. PostgreSQL verifier and setter functions

The database-side verifier/setter functions must:

1. Be owned by a dedicated `NOLOGIN` role that is not a member of the runtime role.
2. Run as `SECURITY DEFINER` with a fixed, trusted `search_path`; schema-qualify referenced objects and use no dynamic SQL.
3. Have explicit ownership and grants. Revoke default/public execution and grant `EXECUTE` only to the exact runtime role and only for the functions needed by the application.
4. Read verification keys only through protected database objects. The runtime role must have no direct SELECT/INSERT/UPDATE/DELETE access to the key store and no ability to alter verifier functions or their owner.
5. Verify the key identifier, domain/version, canonical claims, tag length and HMAC in constant time where the chosen PostgreSQL implementation permits it.
6. Verify current authorization state: an active, non-deleted user and active membership for tenant context; an active, non-revoked credential bound to the claimed organization for agent context.
7. Return false or raise a controlled, non-sensitive error for invalid context. RLS must produce default-deny behavior; no malformed or invalid context may fall back to an unscoped query.
8. Refuse a second, different context in the same transaction. Repeating the same valid context is idempotent.
9. Avoid leaking key material, tags, token digests, or detailed verification reasons through SQL errors, application responses, audit metadata, or logs.

The function owner must not be the runtime role. The implementation must explicitly reason about table ownership, `FORCE ROW LEVEL SECURITY`, policy recursion, and the minimal reads required to validate membership and credentials. Do not solve recursion by granting the runtime broad table access or by silently enabling `BYPASSRLS`.

## 5. Key provisioning and rotation

No signing key may appear in a migration, source file, example that can be copied into production, commit, test output, or log.

Provisioning is an operator/secret-manager operation outside Git. The API signing material and the protected database verifier key material must be synchronized through the approved secret-management process. The key store must be inaccessible directly to the runtime role.

Requirements:

- No production default key and no implicit development fallback. Missing or unavailable key material is fail-closed.
- CI uses per-run ephemeral test keys only; they are generated at runtime and never persisted as repository secrets or artifacts.
- Each key has a non-secret identifier and explicit status/validity metadata.
- Rotation is versioned and atomic. The API signs with the active key; the verifier may accept a previous key only for a documented, bounded overlap window.
- Revocation of an old key must invalidate its tags after the overlap window. Tests must cover already-open transactions, new transactions, old tags, new tags, and unknown key identifiers.
- Key material must not be returned by diagnostic endpoints or included in SQL/application logs.

This ADR does not create, store, or provision any real key.

## 6. RLS policy behavior

RLS policies must validate the authenticated context, not merely the presence or parseability of GUC values.

For every protected operation:

- Missing organization, actor/credential, key identifier, or tag: deny.
- Direct `set_config` with claims but no tag: deny.
- Random, truncated, malformed, expired, unknown-key, or otherwise forged tag: deny.
- A valid tag replayed with different organization/user/credential claims: deny.
- Tenant tag used in the agent domain, or agent tag used in the tenant domain: deny.
- Valid tenant context with inactive/deleted user or revoked/missing membership: deny.
- Valid agent context with revoked, missing, or cross-tenant credential: deny.
- A different second context in the same transaction: reject before any context mutation.
- A valid context: permit only rows belonging to the authenticated tenant and actor/credential rules for that table.

The policies must cover the real identity, session, invitation, audit, infrastructure, metric, and credential tables according to the reviewed data-access matrix. A table must not be treated as tenant-safe merely because its current API route performs an application-layer filter.

## 7. Runtime transaction lifecycle

The API must establish the authenticated context only after validating the user session and active membership, or after validating the agent credential.

The setter call and all tenant-scoped SQL must use the same SQLAlchemy session, connection, and transaction:

1. Begin the transaction.
2. Establish the authenticated context through the database setter.
3. Execute tenant-scoped reads/writes.
4. Commit or roll back the business work and its audit event atomically.

The implementation must cover commit, rollback, nested transactions/savepoints, exceptions during context setup, exceptions after context setup, and reuse of a pooled connection. `pool_reset_on_return="rollback"` is defense in depth only; it is not the trust mechanism.

The implementation must not establish tenant context before a transaction exists, switch context mid-transaction, or issue tenant queries on a different connection from the verified setter call.

HTTP conflict mapping must preserve the PR #124 behavior: a tenant-context conflict is a controlled HTTP 409, not an unhandled 500 or an invalid-credential 401.

## 8. Least-privilege grants and worker identity

Before changing grants, complete and independently review the table-by-table DML inventory from PR #126 against all API and Worker paths.

The implementation must remove blanket runtime DML grants and permissive default privileges. Grant only the operations required for each table. Future tables must not inherit broad DML automatically; their grants must be reviewed explicitly in their migration.

The current candidate Worker task `eii.healthcheck` performs no database DML. Do not grant the Worker write access merely because it shares an application role today. Any future Worker task must declare its table operations and tenant/agent context requirements. Prefer a separate narrowly scoped worker identity when real worker persistence is introduced.

Grant and ownership changes are security-sensitive. This ADR records the design direction only; applying them requires explicit project-owner approval and a reviewed migration plan.

## 9. Revocation concurrency and isolation semantics

Membership and agent-credential revocation can race with an in-flight request. The implementation must document the linearization point at which a request is considered authorized and the supported PostgreSQL isolation levels.

Add integration tests for revocation concurrent with reads and writes under at least READ COMMITTED and REPEATABLE READ. A request must not gain access after the verifier can no longer prove the relevant membership/credential. Where the transaction snapshot or lock ordering cannot provide the required guarantee, fail closed and document the retry/error behavior.

The tests must also cover simultaneous key rotation and context verification. Avoid deadlocks by documenting a consistent lock order for membership/credential rows and key metadata.

## 10. Performance and observability

Measure verifier cost and query plans on the real protected tables at representative row counts. If verification is expensive, optimize evaluation per statement or use a safe transaction-local verified state only if the database proves that state cannot be forged or replayed. Performance work must not remove HMAC verification from RLS.

Log only non-sensitive metadata such as verifier outcome category, key identifier, policy/table category, and correlation ID where appropriate. Never log signing keys, HMAC tags, raw agent tokens, credential digests, or full signed payloads.

## 11. Mandatory acceptance tests

The implementation PR is one atomic integration lot based on the exact #122 HEAD. Database functions/policies, Python helper, SQLAlchemy lifecycle, grants, and tests must land together in that PR; a DB-only policy migration that breaks existing routes is not an acceptable intermediate.

Required tests include:

### Positive paths

- Authenticated user can read/write permitted rows in its active organization.
- A user belonging to two organizations can establish either valid organization context in separate transactions.
- An active agent credential can read/ingest only within its organization.
- Tenant and agent domains use distinct test vectors and verify only in their own domain.
- Same valid context repeated within a transaction is idempotent.
- Audit event and business mutation commit or roll back together.

### Negative and tamper paths

- Direct `set_config` without a tag.
- Forged, truncated, malformed, wrong-domain, wrong-key, expired, or unknown-key tag.
- Replay a valid tag with a different organization, user, or credential digest.
- Switch tenant/actor/agent after context has been established.
- Inactive/deleted user, revoked/missing membership, revoked/missing agent credential.
- Runtime attempts to read or mutate the key store, alter verifier functions, or execute ungranted table operations.
- Cross-tenant SELECT/INSERT/UPDATE/DELETE on every protected real application table.
- Runtime role cannot use superuser, schema-owner, migrator, or `BYPASSRLS` privileges.

### Lifecycle and concurrency paths

- Commit, rollback, nested/savepoint rollback, exception during setter, exception after setter, and pooled connection reuse.
- Key rotation with already-open and new transactions, previous-key overlap, and old-key revocation.
- Concurrent membership/credential revocation under READ COMMITTED and REPEATABLE READ.
- One linear Alembic head; upgrade, downgrade to base, and re-upgrade.
- HTTP 409 mapping for tenant-context conflicts in user and agent routes.

The exact-head CI must include real PostgreSQL integration tests under the non-superuser runtime role, API lint/tests, Web contract/build tests, Compose smoke, Docker non-root checks, Gitleaks, and explicit report-only dependency audit results.

## 12. Consequences and limits

Positive consequences:

- Direct SQL writes to custom settings no longer suffice to forge tenant or agent context.
- RLS policies can validate an authenticated claim rather than trusting a caller-controlled string.
- Key rotation, revocation, and failure behavior become explicit and testable.
- Least-privilege grants are reviewed against actual DML rather than assumed from route names.

Costs and residual risks:

- The API and database need coordinated key provisioning and rotation.
- `SECURITY DEFINER` functions and key storage require careful ownership, schema, grant, and review discipline.
- HMAC verification adds database CPU and query-planning considerations.
- A compromised API process/host or database owner can still defeat this boundary.
- The mechanism does not replace application authorization or a future independent penetration test.

## 13. Implementation and approval boundary

This ADR is a design record, not an implementation or production-security approval.

The implementation must be a small, reviewable child of PR #122 at the exact base SHA stated above. Do not merge/cherry-pick the divergent #112/#124 chain. Port only the reviewed helper invariants and HTTP 409 mapping where needed, with attribution based on GitHub evidence.

No real secret, production key, deployment, data change, or permission/grant/policy change is performed by this documentation PR. Sensitive grant and RLS changes require explicit project-owner approval before implementation is applied to an integrated branch.

The branch remains Draft until:
- the complete atomic implementation and mandatory negative tests exist;
- exact-head CI is green;
- an independent PostgreSQL/security review records the exact SHA and findings;
- the project owner explicitly approves the sensitive grant/policy migration.
