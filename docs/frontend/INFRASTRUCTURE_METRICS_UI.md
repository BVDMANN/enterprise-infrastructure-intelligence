# Infrastructure metrics UI

The authenticated web console exposes the read-only route
`/infrastructure/metrics`.

## Data source

The page reads persisted samples from:

`GET /api/v1/organizations/{organization_id}/infrastructure/assets/{asset_id}/metrics`

The browser client includes the HttpOnly session cookie, disables HTTP caching,
URL-encodes organization and asset identifiers, and supports the API's
`metric_name`, `since`, `until` and `limit` filters. The page currently
exposes the metric-name and bounded result-limit filters; date filtering remains
available to API clients.

The server still enforces the active organization membership and
`infrastructure.read` permission. The UI does not accept a tenant identifier
from metric records as an authorization decision.

## What is delivered

- Organization and asset selectors populated by the authenticated APIs.
- Read-only list of persisted samples, including value, unit, ingestion source,
  source timestamp and API receive timestamp.
- Explicit loading, empty, unauthorized, forbidden, not-found and API error
  states.
- Manual refresh; no automatic polling.
- A navigation entry under Infrastructure.
- A dedicated API-client contract test for encoded IDs, filters, limit bounds,
  session credentials and authorization errors.

## Explicit limitations

This page does not generate or simulate metrics. It displays only rows returned
by the API. The operator write endpoint is part of the integrated backend.
Agent credential lifecycle and ingestion are not included in this demo
integration yet. This page does not submit samples.

No packaged collector, automatic polling, live CPU/RAM view, alert threshold,
incident workflow, chart aggregation or real-time transport is claimed. A
healthy-looking inventory status is not inferred from the presence or absence
of metric samples.
