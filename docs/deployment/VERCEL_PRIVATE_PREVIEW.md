# EII — private Vercel preview

## Status and deployment boundary

This document prepares a protected **Preview** deployment for the authenticated Next.js frontend. It does not create a Vercel project, deploy code, publish a URL, configure secrets, or change access controls.

At preparation time, the Vercel integration returned no accessible teams or Git-linked projects. A project owner must connect the repository in the Vercel dashboard before any preview can exist. Do not treat a successful GitHub build as a deployed preview.

The frontend in this branch is the API-backed candidate from PR #122. It is not yet merged into `main`.

## Vercel project settings

Create/link one Vercel project for this repository with:

| Setting | Value |
| --- | --- |
| Git repository | `BVDMANN/enterprise-infrastructure-intelligence` |
| Root Directory | `apps/web` |
| Framework Preset | Next.js |
| Production Branch | `main` |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | Next.js default (`.next`) |
| Preview branch for this PR | `deploy/private-vercel-preview` |

The project root must be `apps/web`: the package manifest and lockfile are located there. Do not set the repository root as the project root.

## Deployment Protection — mandatory

Before connecting Git deployments or allowing a preview URL to be shared:

1. Enable Vercel Deployment Protection for **all Preview deployments**.
2. Select **Vercel Authentication** (team-member authentication).
3. Confirm only explicitly invited team members can open a preview.
4. Keep Production deployment disabled for this preparation PR; do not promote or alias a preview to production.
5. If the account/plan does not offer a protection mode that restricts previews to authorized people, stop. Do not publish an unprotected preview as a substitute.

The Vercel integration currently reports no accessible teams. The owner must select the correct Vercel team/account and confirm the protection setting in the dashboard. No team ID, project ID, domain, or preview URL is available to this PR.

## Backend connectivity — required before a functional preview

The web app is not a standalone static dashboard. It calls the authenticated EII API for organizations, memberships, inventory, audit events and metric history. The current API/worker/database stack is defined in Docker Compose for local/CI use; no publicly reachable API origin is verified.

Before the first functional preview, provide an HTTPS API origin reachable from Vercel and set this **Preview-only** project environment variable:

- `EII_API_ORIGIN=https://<your-api-host>`

It must be an origin only: HTTPS scheme, hostname and optional port; no path, query, fragment, credentials or trailing slash. The Next.js rewrite proxies browser `/api/*` and `/health` requests server-side to that origin. The browser therefore uses same-origin requests and does not need a public API URL.

The Next.js build intentionally fails on Vercel if `EII_API_ORIGIN` is missing, invalid, non-HTTPS, or points to a local destination. The local-host guard rejects `localhost` and its subdomains, the full IPv4 loopback range `127.0.0.0/8`, IPv6 unspecified/loopback addresses, deprecated IPv4-compatible IPv6 addresses in `::/96`, and IPv4-mapped IPv6 literals. It normalizes IPv6 words before checking so alternate textual spellings cannot bypass the guard. This prevents a broken preview silently sending requests to a loopback or unspecified destination inside the Vercel build/runtime environment.

### Backend settings to configure at the API host

- `API_ENV=production` so session cookies are Secure.
- `CORS_ORIGINS` must contain the exact Vercel preview origin (JSON array), for example `["https://<protected-preview-host>"]`. Use the stable branch preview alias actually assigned by Vercel; do not use a broad wildcard.
- `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY` and any migrator credential belong only in the backend provider's secret manager. They must never be set as `NEXT_PUBLIC_*` variables or committed.
- Keep the existing HttpOnly session cookie, CSRF header and server-side authorization checks. Do not weaken cookie, CORS or CSRF settings to make the preview work.

Because the preview origin and API host are not yet provisioned, the exact CORS allowlist cannot be finalized in this PR. No production credentials or real secrets are requested or included.

## Private-preview acceptance checklist

A preview is accepted only after all of the following are verified against its exact deployment URL and commit:

- [ ] Opening the Preview URL in a signed-out browser shows Vercel Authentication, not the application.
- [ ] An authorized team member can open the preview.
- [ ] The dashboard loads from the candidate branch; no page falls back silently to fixture data.
- [ ] Browser requests to `/api/*` are same-origin and are proxied to the configured HTTPS API.
- [ ] Login sets an HttpOnly, Secure session cookie; the browser cannot read the session token.
- [ ] CSRF-protected mutations succeed; invalid/missing CSRF tokens are rejected.
- [ ] Organizations, users/roles, infrastructure, audit and persisted metrics render from the API.
- [ ] Signed-out application API access is rejected; no tenant data is visible across organizations.
- [ ] No CORS, mixed-content, browser-console or failed-network errors remain.
- [ ] The exact commit SHA, deployment URL, protection setting and browser test result are recorded.

## Explicit non-goals

This PR does not deploy the FastAPI backend, PostgreSQL, Redis, Celery Worker or Linux agent. Vercel hosting of the frontend alone does not make the complete EII stack internet-accessible. It also does not create demo users, seed real customer data, add secrets, change GitHub/Vercel permissions, or deploy to Production.
