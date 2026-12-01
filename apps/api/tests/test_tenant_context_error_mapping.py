"""HTTP contract tests for tenant-context conflicts."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials

from app.core import authorization
from app.db.tenant_context import TenantContextConflictError
from app.routers import agent_ingestion


def _raise_context_conflict(*args, **kwargs):
    raise TenantContextConflictError("context conflict")


def test_organization_dependency_maps_context_conflict_to_409(monkeypatch) -> None:
    organization = SimpleNamespace(id=uuid4())
    current_user = SimpleNamespace(id=uuid4())
    monkeypatch.setattr(
        authorization,
        "get_organization_for_user",
        lambda *args: organization,
    )
    monkeypatch.setattr(authorization, "require_permission", lambda *args: None)
    monkeypatch.setattr(
        authorization,
        "set_current_organization",
        _raise_context_conflict,
    )

    dependency = authorization.require_organization_permission("assets:read")
    with pytest.raises(HTTPException) as exc_info:
        dependency(
            organization_id=organization.id,
            current_user=current_user,
            db=object(),
        )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == "Tenant context conflict"


def test_agent_auth_dependency_maps_context_conflict_to_409(monkeypatch) -> None:
    monkeypatch.setattr(
        agent_ingestion,
        "authenticate_agent_credential",
        _raise_context_conflict,
    )
    credentials = HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials="eii_agent_test",
    )

    with pytest.raises(HTTPException) as exc_info:
        agent_ingestion.get_authenticated_agent(credentials, db=object())

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == "Tenant context conflict"


def test_agent_metrics_maps_context_conflict_to_409(monkeypatch) -> None:
    credential = SimpleNamespace(
        organization_id=uuid4(),
        asset_id=uuid4(),
        created_by_user_id=uuid4(),
        id=uuid4(),
    )
    asset = SimpleNamespace(last_seen_at=None)

    class FakeDatabase:
        rolled_back = False

        def rollback(self) -> None:
            self.rolled_back = True

    db = FakeDatabase()
    monkeypatch.setattr(
        agent_ingestion,
        "_require_bound_asset",
        lambda *args: asset,
    )
    monkeypatch.setattr(
        agent_ingestion,
        "create_infrastructure_metric",
        _raise_context_conflict,
    )
    payload = SimpleNamespace(
        samples=[SimpleNamespace(model_dump=lambda: {})],
    )

    with pytest.raises(HTTPException) as exc_info:
        agent_ingestion.ingest_metrics(
            payload,
            response=Response(),
            credential=credential,
            db=db,
        )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == "Tenant context conflict"
    assert db.rolled_back is True
