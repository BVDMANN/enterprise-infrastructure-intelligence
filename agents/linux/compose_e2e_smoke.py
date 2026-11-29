#!/usr/bin/env python3
"""Exercise the real Linux collector against the Compose API and PostgreSQL.

This script is intended for the disposable CI Compose stack. It bootstraps an
isolated user through the database admin connection because no public
self-registration route exists; it creates the organization, membership,
asset and agent credential through the public operator API. The fixture is
left to the job's disposable Compose volume cleanup.
"""

from __future__ import annotations

import hashlib
import http.cookiejar
import io
import json
import logging
import secrets
import subprocess
import uuid
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

from collector import AgentClient, run_forever

API_URL = "http://127.0.0.1:8000"
ORIGIN = "http://localhost:3000"
ADMIN_DATABASE_URL = (
    "postgresql+psycopg://eii:change_me_dev_only@db:5432/eii"
)

SEED_SCRIPT = r"""
import json
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.identity import User
from app.services.passwords import hash_password

engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
with Session(engine) as db:
    user = User(
        email=__EII_E2E_EMAIL__,
        display_name="CI Agent E2E Owner",
        password_hash=hash_password(__EII_E2E_PASSWORD__),
    )
    db.add(user)
    db.commit()
    print(json.dumps({"user_id": str(user.id)}))
engine.dispose()
"""

VERIFY_SCRIPT = r"""
import json
import os
from uuid import UUID

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.agents import InfrastructureAgentCredential
from app.models.audit import AuditEvent
from app.models.infrastructure import InfrastructureAsset
from app.models.infrastructure_metrics import InfrastructureMetric

engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
organization_id = UUID(__EII_E2E_ORG_ID__)
asset_id = UUID(__EII_E2E_ASSET_ID__)
credential_id = UUID(__EII_E2E_CREDENTIAL_ID__)
expected_token_hash = __EII_E2E_TOKEN_HASH__

with Session(engine) as db:
    metrics = db.scalars(
        select(InfrastructureMetric)
        .where(InfrastructureMetric.organization_id == organization_id)
        .where(InfrastructureMetric.asset_id == asset_id)
    ).all()
    asset = db.get(InfrastructureAsset, asset_id)
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.organization_id == organization_id)
        .where(
            AuditEvent.event_type == "infrastructure.agent.metrics.ingested"
        )
    ).all()
    credential = db.get(InfrastructureAgentCredential, credential_id)

    details = [event.details for event in events]
    print(json.dumps({
        "metric_count": len(metrics),
        "metric_sources": sorted({item.ingestion_source for item in metrics}),
        "asset_last_seen": asset is not None and asset.last_seen_at is not None,
        "audit_count": len(events),
        "audit_details": details,
        "credential_digest_matches": (
            credential is not None
            and credential.token_hash == expected_token_hash
        ),
    }))
engine.dispose()
"""


class _StopAfterOneCycle:
    """Duck-typed stop event that lets run_forever execute exactly one cycle."""

    def __init__(self) -> None:
        self._finished = False

    def is_set(self) -> bool:
        return self._finished

    def wait(self, _timeout: float | None = None) -> bool:
        self._finished = True
        return True


def _compose_python(script: str) -> dict[str, object]:
    command = ["docker", "compose", "exec", "-T", "-e", f"DATABASE_URL={ADMIN_DATABASE_URL}"]
    command.extend(["api", "python", "-"])
    completed = subprocess.run(
        command,
        input=script,
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if completed.returncode != 0:
        detail = completed.stderr[-3000:].strip()
        raise RuntimeError(
            f"Compose database verification helper failed ({completed.returncode}): {detail}"
        )
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("Compose database helper returned no result")
    try:
        result = json.loads(lines[-1])
    except json.JSONDecodeError:
        raise RuntimeError("Compose database helper returned invalid JSON") from None
    if not isinstance(result, dict):
        raise RuntimeError("Compose database helper returned an unexpected result")
    return result


def _api_request(
    opener,
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    expected_status: int = 200,
):
    request_headers = {"Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    body = None
    if payload is not None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request = Request(
        f"{API_URL}{path}",
        data=body,
        headers=request_headers,
        method=method,
    )
    try:
        with opener.open(request, timeout=15) as response:
            status_code = response.status
            raw = response.read(1024 * 1024)
    except HTTPError as exc:
        if exc.code != expected_status:
            raise RuntimeError(
                f"API request {method} {path} returned HTTP {exc.code}"
            ) from None
        status_code = exc.code
        raw = exc.read(1024 * 1024)
    if status_code != expected_status:
        raise RuntimeError(
            f"API request {method} {path} returned unexpected HTTP {status_code}"
        )
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError(f"API request {method} {path} returned invalid JSON") from None


def _run_one_cycle(client: AgentClient, *, level: int) -> str:
    logger = logging.getLogger("eii-linux-agent")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    previous_level = logger.level
    logger.setLevel(level)
    logger.addHandler(handler)
    try:
        run_forever(client, interval=10, stop_event=_StopAfterOneCycle())
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
        handler.close()
    return stream.getvalue()


def main() -> int:
    suffix = uuid.uuid4().hex[:12]
    email = f"ci-e2e-{suffix}@example.invalid"
    password = secrets.token_urlsafe(24)
    slug = f"ci-agent-e2e-{suffix}"
    external_id = f"ci-agent-host-{suffix}"

    seed_script = (
        SEED_SCRIPT
        .replace("__EII_E2E_EMAIL__", json.dumps(email))
        .replace("__EII_E2E_PASSWORD__", json.dumps(password))
        .replace("__EII_E2E_SLUG__", json.dumps(slug))
        .replace("__EII_E2E_EXTERNAL_ID__", json.dumps(external_id))
    )
    seeded = _compose_python(seed_script)
    if not seeded.get("user_id"):
        raise RuntimeError("Database fixture did not create the operator user")

    cookies = http.cookiejar.CookieJar()
    operator = build_opener(HTTPCookieProcessor(cookies))
    login = _api_request(
        operator,
        "/api/v1/auth/login",
        method="POST",
        payload={"email": email, "password": password},
        headers={"Origin": ORIGIN},
    )
    csrf_token = str(login["csrf_token"])
    operator_headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf_token}

    organization = _api_request(
        operator,
        "/api/v1/organizations",
        method="POST",
        payload={"name": "CI Agent E2E", "slug": slug},
        headers=operator_headers,
        expected_status=201,
    )
    organization_id = str(organization["id"])
    asset_created = _api_request(
        operator,
        f"/api/v1/organizations/{organization_id}/infrastructure/assets",
        method="POST",
        payload={
            "name": "CI Linux agent host",
            "asset_type": "server",
            "external_id": external_id,
            "status": "unknown",
        },
        headers=operator_headers,
        expected_status=201,
    )
    asset_id = str(asset_created["id"])
    asset_path = (
        f"/api/v1/organizations/{organization_id}/infrastructure/assets/{asset_id}"
    )
    credential_collection = f"{asset_path}/agents"

    created = _api_request(
        operator,
        credential_collection,
        method="POST",
        payload={"name": "ci-compose-e2e", "expires_in_days": 1},
        headers=operator_headers,
        expected_status=201,
    )
    credential_id = str(created["id"])
    token = str(created["token"])
    if not token.startswith("eii_agent_"):
        raise RuntimeError("Credential creation returned an invalid token format")

    listed = _api_request(operator, credential_collection)
    if not isinstance(listed, list) or len(listed) != 1:
        raise RuntimeError("Credential metadata listing returned an unexpected result")
    if "token" in listed[0] or "token_hash" in listed[0]:
        raise RuntimeError("Credential metadata endpoint exposed secret material")

    # A bearer credential is already bound to one organization and asset.
    # Caller-supplied scope identifiers must be rejected, not trusted or ignored.
    unscoped_probe = _api_request(
        operator,
        "/api/v1/agent/metrics",
        method="POST",
        payload={
            "organization_id": str(uuid.uuid4()),
            "asset_id": str(uuid.uuid4()),
            "samples": [
                {
                    "metric_name": "security.tenant_spoof_probe",
                    "metric_value": "1",
                    "unit": "count",
                }
            ],
        },
        headers={"Authorization": f"Bearer {token}"},
        expected_status=422,
    )
    error_details = (
        unscoped_probe.get("detail")
        if isinstance(unscoped_probe, dict)
        else None
    )
    rejected_fields = {
        tuple(item.get("loc", []))
        for item in error_details
        if isinstance(item, dict) and item.get("type") == "extra_forbidden"
    } if isinstance(error_details, list) else set()
    if not {
        ("body", "organization_id"),
        ("body", "asset_id"),
    }.issubset(rejected_fields):
        raise RuntimeError(
            "Agent API did not explicitly reject caller-supplied tenant/asset identifiers"
        )

    agent = AgentClient(API_URL, token)
    success_log = _run_one_cycle(agent, level=logging.INFO)
    if "Submitted " not in success_log:
        raise RuntimeError("Linux collector did not complete a successful ingestion cycle")
    if token in success_log:
        raise RuntimeError("Linux collector logs exposed the bearer token")

    asset = _api_request(operator, asset_path)
    metrics = _api_request(operator, f"{asset_path}/metrics?limit=100")
    if not isinstance(metrics, list) or not metrics:
        raise RuntimeError("No persisted metrics were returned by the tenant API")
    if any(item.get("ingestion_source") != "agent_api" for item in metrics):
        raise RuntimeError("Persisted metrics contain an unexpected ingestion source")
    metric_names = {item.get("metric_name") for item in metrics}
    if "security.tenant_spoof_probe" in metric_names:
        raise RuntimeError("Rejected tenant/asset spoofing probe was persisted as a metric")
    if not {"memory.used_bytes", "filesystem.root.used_bytes"}.issubset(metric_names):
        raise RuntimeError("Collector output is missing expected host metrics")
    if not asset.get("last_seen_at"):
        raise RuntimeError("Agent heartbeat did not update asset last_seen_at")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    verify_script = (
        VERIFY_SCRIPT
        .replace("__EII_E2E_ORG_ID__", json.dumps(organization_id))
        .replace("__EII_E2E_ASSET_ID__", json.dumps(asset_id))
        .replace("__EII_E2E_CREDENTIAL_ID__", json.dumps(credential_id))
        .replace("__EII_E2E_TOKEN_HASH__", json.dumps(token_hash))
    )
    verified = _compose_python(verify_script)
    if verified.get("metric_count") != len(metrics):
        raise RuntimeError("API and PostgreSQL metric counts do not match")
    if verified.get("metric_sources") != ["agent_api"]:
        raise RuntimeError("PostgreSQL contains an unexpected metric source")
    if not verified.get("asset_last_seen"):
        raise RuntimeError("PostgreSQL did not persist the agent heartbeat")
    if verified.get("audit_count") != 1:
        raise RuntimeError("Expected exactly one atomic agent-ingestion audit event")
    audit_details = verified.get("audit_details", [{}])[0]
    if audit_details.get("sample_count") != len(metrics):
        raise RuntimeError("Audit event sample count does not match persisted metrics")
    if audit_details.get("ingestion_source") != "agent_api":
        raise RuntimeError("Audit event has an unexpected ingestion source")
    if not verified.get("credential_digest_matches"):
        raise RuntimeError("Stored agent credential is not the expected SHA-256 digest")
    if token in json.dumps(verified.get("audit_details", []), sort_keys=True):
        raise RuntimeError("Audit event contains the bearer token")

    _api_request(
        operator,
        f"{credential_collection}/{credential_id}",
        method="DELETE",
        headers=operator_headers,
        expected_status=204,
    )
    revoked_log = _run_one_cycle(agent, level=logging.ERROR)
    if "Agent API returned HTTP 401" not in revoked_log:
        raise RuntimeError("Revoked credential was not rejected with HTTP 401")
    if token in revoked_log:
        raise RuntimeError("Collector logs exposed the revoked bearer token")

    asset_after_revoke = _api_request(operator, asset_path)
    if asset_after_revoke.get("last_seen_at") != asset.get("last_seen_at"):
        raise RuntimeError("Rejected post-revocation heartbeat changed asset presence")

    print(
        "Compose E2E passed: tenant/asset overrides rejected (HTTP 422); "
        "Linux collector → heartbeat + "
        f"{len(metrics)} persisted agent metrics + audit; credential revocation → HTTP 401."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
