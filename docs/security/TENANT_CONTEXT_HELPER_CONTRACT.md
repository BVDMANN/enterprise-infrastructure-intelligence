# Tenant context helper contract

**Status:** Implemented application-helper invariant; independent review required.  
**Scope:** PostgreSQL transactions used by the API runtime.  
**Related:** P1-A8 trusted tenant-context prototype (separate, not integrated by this change).

## Contract

The production helper `app.db.tenant_context.set_current_organization` may establish one organization and at most one user identity in a PostgreSQL transaction.

- Repeating the same organization/user context is idempotent.
- Attempting to change the organization in the same transaction raises `TenantContextConflictError` before either GUC is changed.
- Attempting to change an already-established user identity in the same transaction raises the same exception.
- A call that omits `user_id` does not clear an existing transaction-local user identity.
- A new transaction may establish a different organization after the previous transaction commits or rolls back. The `set_config(..., true)` values are transaction-local.

The FastAPI authorization dependency and the authenticated agent-credential path both call this helper after resolving the organization/credential from server-side identity data. This guard therefore detects accidental cross-tenant or cross-actor switching through those application call paths.

## Security boundary and limitations

This is an **application-helper invariant**, not a database trust boundary. A caller that can execute arbitrary SQL as the runtime role can still call PostgreSQL `set_config` directly and bypass this Python guard. The separate HMAC/advisory-lock P1-A8 prototype is not integrated into the production SQLAlchemy transaction manager by this change.

Do not describe this lot as complete production tenant isolation or as protection against arbitrary SQL execution. The database RLS policies and least-privilege runtime role remain necessary; the HMAC prototype requires its own independent design/security review before any production adoption.

## Verification

The PostgreSQL application-table integration job uses the non-superuser runtime role and real RLS-protected inventory/audit tables. It verifies:

1. Missing context remains default-deny.
2. Tenant A can read only A and cross-tenant writes remain denied.
3. A→B and actor A→B context changes through the production helper are rejected within one transaction.
4. The original A context remains usable after a rejected switch.
5. Omitting `user_id` does not clear the established actor.
6. Tenant B can be established in a fresh transaction; a non-member sees no rows and B's active member sees B.
7. Transaction-local context does not leak into the next transaction on the pooled runtime connection.
8. Existing audit append-only and runtime privilege-denial checks remain intact.

No schema migration is required.

## Agent lookup digest and HTTP conflict handling

The production helper `set_current_agent_token_hash` follows a separate, narrower
transaction-local contract:

- Repeating the same non-empty SHA-256 digest is idempotent.
- A different non-empty digest is rejected while a digest is already set.
- Passing `None` explicitly clears the lookup digest; this is required by the
  current credential lookup flow before it establishes the authenticated
  organization context.
- A new digest may be set after that explicit clear, and the value must not
  leak into the next transaction.

`TenantContextConflictError` is an application conflict, not an invalid
credential. The user organization dependency and agent authentication/metric
ingestion paths map it to HTTP 409 rather than an unhandled 500 or a misleading
401. This mapping does not strengthen the database trust boundary: arbitrary
SQL using the runtime role can still modify caller-settable GUCs directly.

The PostgreSQL runtime-role test covers same-digest idempotence, a rejected
digest switch, explicit clear/re-establishment, and transaction reset. Unit
tests cover the user and agent HTTP 409 mappings.
