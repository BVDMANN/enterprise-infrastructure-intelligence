"""Transaction-local tenant and agent lookup context for PostgreSQL RLS."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


class TenantContextConflictError(ValueError):
    """Raised when a transaction attempts to change its tenant or actor context."""


def set_current_organization(
    db: Session,
    organization_id: UUID,
    user_id: UUID | None = None,
) -> None:
    """Set one tenant/user context for the current PostgreSQL transaction.

    Repeating the same context is idempotent. A different organization or
    actor is rejected before either GUC is changed. Omitting user_id never
    clears an existing transaction-local user context.

    This helper-level invariant prevents accidental context switching through
    the application API. It is not a database trust boundary against arbitrary
    SQL that calls set_config directly; the separate HMAC P1-A8 prototype is
    not integrated by this function.
    """
    if db.get_bind().dialect.name != "postgresql":
        return

    current_organization_id, current_user_id = db.execute(
        text(
            "SELECT "
            "NULLIF(current_setting('app.current_organization_id', true), ''), "
            "NULLIF(current_setting('app.current_user_id', true), '')"
        )
    ).one()

    requested_organization_id = str(organization_id)
    requested_user_id = str(user_id) if user_id is not None else None

    if (
        current_organization_id is not None
        and current_organization_id != requested_organization_id
    ):
        raise TenantContextConflictError(
            "Organization context cannot change within a transaction"
        )

    if (
        requested_user_id is not None
        and current_user_id is not None
        and current_user_id != requested_user_id
    ):
        raise TenantContextConflictError(
            "User context cannot change within a transaction"
        )

    db.execute(
        text(
            "SELECT set_config("
            "'app.current_organization_id', :organization_id, true)"
        ),
        {"organization_id": requested_organization_id},
    )
    if requested_user_id is not None:
        db.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": requested_user_id},
        )


def set_current_agent_token_hash(db: Session, token_hash: str | None) -> None:
    """Expose one digest at a time to the transaction-local agent lookup policy.

    Repeating the same digest is idempotent. A different non-empty digest is
    rejected until the caller explicitly clears the lookup context with None.
    This remains an application-helper invariant, not a database trust boundary.
    """
    if token_hash is not None and (
        len(token_hash) != 64
        or any(character not in "0123456789abcdef" for character in token_hash)
    ):
        raise ValueError("Agent token hash must be a lowercase SHA-256 digest")

    if db.get_bind().dialect.name != "postgresql":
        return

    current_token_hash = db.execute(
        text(
            "SELECT NULLIF("
            "current_setting('app.current_agent_token_hash', true), '')"
        )
    ).scalar_one()
    if (
        token_hash is not None
        and current_token_hash is not None
        and current_token_hash != token_hash
    ):
        raise TenantContextConflictError(
            "Agent token lookup context cannot change while a digest is set"
        )

    db.execute(
        text("SELECT set_config('app.current_agent_token_hash', :token_hash, true)"),
        {"token_hash": token_hash or ""},
    )
