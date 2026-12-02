# BACKLOG.md — Enterprise Infrastructure Intelligence

> Priorisation PHASE 1 (MVP) — spécification V3 §21.
> Statuts : `TODO` · `IN_PROGRESS` · `BLOCKED` · `IN_REVIEW` ·
> `TESTED` · `ACCEPTED` · `DEPLOYED`.
> Rappel : développé ≠ testé ≠ accepté ≠ déployé ≠ prêt pour la production.

## PHASE 0 — Fondations (intégrées à main le 01/12/2026)

| Tâche | Statut |
|---|---|
| Audit du repository existant (greenfield confirmé) | ACCEPTED |
| Structure du repository (§6) | ACCEPTED |
| Documentation de base (15 fichiers : 9 docs + ADR_INDEX + 5 ADR) | ACCEPTED |
| Environnements Docker (compose + Dockerfiles) | TESTED — convergence #119 intégrée à main ; CI exacte #395 : 7/7 jobs success ; ports loopback, images non-root et Compose smoke validés ; confirmation du poste local encore à consigner |
| CI initiale (GitHub Actions) | TESTED — 33 runs ; 4 derniers verts, dernier run 4/4 jobs (gitleaks, API, Web, Compose) |
| Squelettes api / web / worker / connecteur-sim | TESTED — re-vérifiés pendant l'audit (pytest 3 passed, build web OK, API live OK, connecteur-sim OK, worker OK) |
| Vérification de l'environnement de dev | ACCEPTED — Docker installé 24/11 (29.1.3 + Compose v5.8.0) ; limites sandbox documentées (PROJECT_STATUS §5) |

### Audit suite — instruction ChatGPT du 25/11 (PR de suivi distincte, non fusionnée)

| Tâche | Statut |
|---|---|
| CI : build des 4 images Docker (`docker-build`) | TESTED — run #54, 4 images construites ; contrôle non-root réussi (uid 999/1000) |
| CI : smoke test `compose up` + healthchecks (`compose-smoke`) | TESTED — run #54 : API/Web/Worker healthy, endpoints vérifiés, connecteur-sim exit 0, ports hôte sur 127.0.0.1 |
| CI : audit de dépendances report-only (`security-audit` : pip-audit + npm audit) | TESTED / REPORT-ONLY — run #54 : pip-audit 16 occurrences / 8 avis uniques ; npm audit 7 vulnérabilités (1 moderate, 5 high, 1 critical). Job vert grâce à `continue-on-error`, pas « zéro vulnérabilité » |
| Conteneurs non-root (USER app / USER node) + `--reload` retiré | TESTED — run #54 : API/Worker/Connector uid 999, Web uid 1000 |
| Healthchecks api / web / worker (+ `.dockerignore` `.env*.local`) | TESTED — run #54 : healthchecks API/Web/Worker verts ; règles `.env*.local` conservées |
| Split requirements API (runtime vs dev) | TESTED — run #54 : installation requirements-dev, ruff et pytest réussis |
| Audit sécurité concret (`docs/security/SECURITY_AUDIT_2026-11-25.md`) | TESTED — revalidé run #54 : pip-audit 16 occurrences / 8 avis uniques (Starlette 0.41.3, pytest 8.3.4) ; npm audit 7 vulnérabilités (1 moderate, 5 high, 1 critical) ; report-only documenté |
| Correction de la description de la PR #2 (affirmations inexactes) | DONE — corps de PR #2 corrigé le 25/11, affirmations fausses retirées |
| Montée FastAPI (starlette ≥ 0.47.2 puis 1.x) — lot dédié avec re-tests | TODO — planifié, pas de patch silencieux |
| Runtime Node 22 (Docker + CI) | TESTED — run #54 : npm ci/lint/typecheck/build + image Docker Web + Compose smoke réussis sur Node 22 |

## PHASE 1 — MVP fonctionnel (candidats en cours ; aucun lot complet intégré à main)

Critère de sortie : un utilisateur peut connecter un environnement de
test, synchroniser des ressources, les visualiser et consulter des
métriques fiables.

| # | Tâche | Statut | Dépendances |
|---|---|---|---|
| P1-01 | Valider le workflow `docker compose up --build` sur le poste de développement ; CI run #54 : 4 images + Compose smoke validés, reste la confirmation locale | TODO | — (bloque P1-02+) |
| P1-02 | Authentification locale + sessions ; OIDC/MFA | IN_REVIEW — socle auth/sessions sur la chaîne candidate #51 ; OIDC/MFA non livrés et rien d'intégré à main | P1-01 |
| P1-03 | Organisations, membres, invitations | IN_REVIEW — provisioning/invitations/statuts sur #54/#59/#60 ; chaîne candidate non intégrée à main | P1-02 |
| P1-04 | Rôles et permissions (RBAC) + tests d'autorisation | IN_REVIEW — RBAC présent dans la chaîne candidate #51/#54 ; non intégré à main | P1-02 |
| P1-05 | Dashboard central (états chargement/vide/erreur, données du backend) | IN_REVIEW — API-backed sur branches #63/#122 ; CI verte mais contrats source-level, pas de recette navigateur ; non intégré à main | P1-04 |
| P1-06 | Infrastructure Manager (inventaire, recherche, filtres, détails) | IN_REVIEW — API assets candidate #61 et UI #62 ; non intégré à main | P1-04 |
| P1-07 | Connecteur de simulation (intégré au dashboard) | TODO | P1-06 |
| P1-08 | Connecteur Proxmox lecture seule (nœuds, VM, conteneurs, métriques) | TODO | P1-06 |
| P1-09 | Connecteur Debian lecture seule (OS, CPU, RAM, stockage, services) | TODO | P1-06 |
| P1-10 | Première collecte de métriques (VictoriaMetrics) | TODO | P1-08/P1-09 |
| P1-11 | Monitoring Center (graphiques, seuils, historique) | TODO | P1-10 |
| P1-12 | Audit de base (journal des opérations sensibles) | IN_REVIEW — audit trail/API/UI sur la chaîne candidate #63 ; non intégré à main | P1-02 |
| P1-A0 | Fondation Alembic + migration `citext` + cycle upgrade/downgrade PostgreSQL 16 | ACCEPTED ON MAIN — convergence intégrée via PR #119, commit `522f6dd`; CI #395 7/7 ; les PR #2/#3/#4 ne sont pas à fusionner en bloc | P1-01 |
| P1-13 | Migrations Alembic des entités métier (organisations, utilisateurs, memberships, RBAC) | IN_REVIEW — chaîne candidate #61 : invitations `0007`, assets `0008`, une seule head vérifiée par run #253 ; pas encore sur main | P1-A0 |
| P1-14 | Tests d'isolation multi-tenant (+ évaluation RLS, ADR-0005) | BLOCKED — la revue #112/#124 confirme le contournement GUC par SQL direct ; frontière DB authentifiée + intégration SQLAlchemy/pool + grants minimaux manquants | P1-04, P1-13 |
| P1-15 | Tests backend / frontend / e2e (Playwright) du MVP | IN_PROGRESS — tests API/CI et contrats source-level présents ; recette navigateur/DOM et parcours Playwright complet non vérifiés | P1-05…P1-12 |
| P1-16 | Documentation mise à jour (API, déploiement, opérations) | IN_PROGRESS — statut et backlog réconciliés dans cette PR ; documentation d'exploitation et de déploiement à finaliser après convergence | P1-15 |

## PHASE 2 — Supervision avancée et opérations

| Tâche | Statut |
|---|---|
| Alerting Center (règles, seuils, déduplication, acquittement) | TODO |
| Incident Management (cycle de vie complet, traçabilité) | TODO |
| Notifications (canaux, escalade) | TODO |
| Automation Engine (workflows, simulation, approbations) | TODO |
| Premières actions contrôlées + vérification post-exécution | TODO |

## PHASE 3 — Cloud et intelligence

| Tâche | Statut |
|---|---|
| AWS Manager (lecture seule, rôles IAM) | TODO |
| Cost Intelligence | TODO |
| AI Operations Assistant (via moteur de politiques) | TODO |
| Analyse d'incidents, recommandations, rapports, tendances | TODO |

## PHASE 4 — Fonctionnalités Enterprise

| Tâche | Statut |
|---|---|
| SSO / MFA avancée | TODO |
| Administration SaaS avancée, quotas | TODO |
| Facturation (Billing & Subscription) | TODO |
| Rapports d'audit avancés, rétention | TODO |
| Renforcement de la résilience, préparation déploiement dédié | TODO |

## PHASE 5 — Préparation commerciale

| Tâche | Statut |
|---|---|
| Site commercial (15 pages, sans clients/références inventés) | TODO |
| Documentation utilisateur / administrateur / déploiement | TODO |
| Démonstration, onboarding, support | TODO |
| Dossier de sécurité, dossier technique, maintenance | TODO |


## Suivi de revue du 25/11/2026 — run CI #54

- Ports Compose 5432/6379/8000/3000 liés à `127.0.0.1`, avec assertion automatisée sur `docker compose config --format json` — TESTED.
- Node 22 (Dockerfile Web + CI) — TESTED : install, lint, typecheck, build, build image et Compose smoke verts.
- Les vulnérabilités Starlette/Pytest et npm restent ouvertes et suivies en report-only ; aucune mise à niveau majeure automatique n'a été appliquée.
- Runtime des actions GitHub encore averti (checkout@v4/setup-node@v4/setup-python@v5 Node 20 forcé vers Node 24) — lot CI séparé.
- Phase 1 : voir `PHASE1_PLAN.md`. L'implémentation métier ne démarre pas avant les critères de sécurité et la validation locale P1-01.


## P1-A8 — evidence and production integration status (02/12/2026)

| Work item | Evidence / status | Acceptance still required |
|---|---|---|
| HMAC transaction marker prototype | #84, run #324 10/10; test fixture + ADR-0009 only | Independent PostgreSQL review; do not treat as production RLS |
| Key rotation serialization prototype | #85, run #326 10/10; test fixture + ADR-0009 only | Review lock duration, read-only contract and pool behavior |
| READ ONLY contract | #86, run #327 10/10; SQLSTATE 25006 asserted | Integrate a documented API behavior if strict read-only requests are supported |
| Revocation serialization | #94, run #341 10/10; test fixture + ADR-0009 only | Review lock ordering/deadlocks and supported isolation levels |
| REPEATABLE READ snapshot behavior | #95, run #342 10/10; test fixture + ADR-0009 only | Keep fail-closed 40001 behavior and require a fresh transaction |
| Production DB-bound tenant context | **BLOCKED — not implemented** | Atomic DB functions/policies + SQLAlchemy transaction lifecycle + minimal grants + key provisioning/rotation + real-table negative tests |
| Helper-level guard / HTTP mapping | #112 review + #124 run #405 11/11 | Useful intermediate protection only; direct SQL `set_config` bypass remains |
| Independent security review | No formal review recorded on #84/#85/#86/#94/#95 | Reviewer must assess PostgreSQL lock semantics, HMAC domain/key handling, grants, revocation races and pool lifecycle |

**Integration rule:** the #84–#95 chain is a prototype branch family and is highly divergent from the #122 application candidate (for example #95: 143 commits ahead / 73 behind). Reuse verified findings and ADR decisions selectively; do not merge/cherry-pick the chain wholesale or ship a DB-only migration that breaks existing API routes.

**Next lot:** create a separate branch from exact #122 HEAD `a733c1d92e0b88d5d27923189fbb412e6d2114c7` and deliver the complete production trust boundary in one reviewable PR. Acceptance requires direct-SQL GUC forgery to yield no cross-tenant reads and rejected writes on real application/metrics tables under the non-superuser runtime role; valid user/agent flows; rollback/savepoint/pool tests; key rotation; concurrent membership/credential revocation; least-privilege grants; migration upgrade/downgrade/re-upgrade; exact-head green CI; and independent PostgreSQL/security review.

## P1-A8 branch mapping and runtime configuration correction (02/12/2026)

The expanded branch-to-PR check corrects the earlier statement that three P1-A8 branches had no matching PR. They are existing stacked candidate PRs:

| Branch | PR | Comparison to #122 HEAD `a733c1d92e0b88d5d27923189fbb412e6d2114c7` |
|---|---:|---:|
| `phase1/p1-a8-context-invalid-membership-tests` | #76 | 114 ahead / 73 behind |
| `phase1/p1-a8-runtime-role-boundary-tests` | #77 | 115 ahead / 73 behind |
| `phase1/p1-a8-adr-transaction-cardinality-review` | #78 | 116 ahead / 73 behind |
| `phase1/p1-a8-single-tenant-context-per-transaction` | #83 | 125 ahead / 73 behind |
| `phase1/p1-a8-authz-row-locks` | #94 | 141 ahead / 73 behind |
| `phase1/p1-a8-repeatable-read-contract` | #95 | 143 ahead / 73 behind |

These refs share an old merge base and broad application diffs. They are not orphan branches or safe small children of #122. Keep the existing PRs as reviewable evidence; do not merge/cherry-pick the chain wholesale. Reuse only isolated, reviewed test and design deltas.

### Runtime-role facts verified in the exact #122 tree

- Compose API and Worker both use `eii_runtime`; the migration one-shot uses `eii_migrator`; the bootstrap administrator is separate. The inspected Compose API/Worker services do not use the bootstrap superuser.
- `infrastructure/postgres/bootstrap-roles.sql` nevertheless grants runtime SELECT/INSERT/UPDATE/DELETE on all public tables and repeats broad DML grants through default privileges. This remains a major least-privilege gap, especially for identity tables not covered by RLS.
- `apps/api/app/db/session.py` has no central tenant-context transaction wrapper. The application policies still trust caller-settable transaction-local GUCs, so direct SQL `set_config` remains a cross-tenant bypass on the RLS-protected tables.
- The Worker shares the candidate runtime DB role, but the inspected task source currently contains only `eii.healthcheck` and performs no database DML. Any future persistence task must justify its own table/operation needs; do not infer Worker DML from the shared role.
- ADR-0007's statement that the API uses the bootstrap `eii` account is stale relative to the Compose configuration inspected at #122 and must be reconciled in the production integration documentation.

No runtime grant, database role, secret, policy, or deployment was changed as part of this documentation correction. Any sensitive grant change requires explicit owner approval after the API/Worker table-by-table DML inventory.


## P1-A8 / documentation CI checkpoint — 02/12/2026 04:13 UTC

The current documentation PR [#125](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/125), exact HEAD `3b04ccf3aa0897c4b26140b26c7bae3b17d339ad`, has completed exact-head GitHub Actions run [#409](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46807996875): **7/7 jobs successful** (API, Web, Compose config, report-only dependency audit, Gitleaks, Docker images, Compose smoke). The audit logs explicitly show pip-audit with no known vulnerabilities and npm audit exit 0 with no known vulnerabilities. Visible ESLint peer-dependency ERESOLVE warnings and the Recharts 2.15.4 deprecation warning remain unresolved. This is documentation-branch validation only; it does not change the P1-A8 production DB-bound blocker or validate a browser deployment.


## P1-A8 / documentation CI checkpoint — 02/12/2026 06:13 UTC

PR [#125](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/125), exact pre-checkpoint HEAD `b57a9978f974a1222171c29a72843f7b89309b39`, has completed exact-head GitHub Actions run [#411](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46822663911): **7/7 jobs successful**. API, Web (tests/lint/typecheck/build), Compose config, report-only dependency audit, Gitleaks, Docker image build and Compose smoke all succeeded. The audit log explicitly reports pip-audit with no known vulnerabilities and npm audit exit code 0 with no known vulnerabilities reported. The smoke log confirms DB, Redis, API, Web and Worker healthy, all four published host ports on `127.0.0.1`, Alembic upgrade to `0001_pg_extensions`, and connector simulation exit code 0.

Visible warnings remain: three npm ERESOLVE peer-dependency overrides involving ESLint 10.15.0 versus the ESLint 9.39.5 peer expectation, and deprecated Recharts 2.15.4. No remediation is claimed.

This exact-head result does not validate subsequent documentation commits. The P1-A8 DB trust-boundary and broad runtime DML/default-privilege gap remain open; no database grant, role, policy, secret or deployment was changed. No local tests or browser acceptance are claimed. Keep PR #125 Draft pending the fresh exact-head CI run and independent review.


## P1-A8 / documentation CI checkpoint — 02/12/2026 07:04 UTC

PR [#125](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/125), exact HEAD `5bc17b7a6660e3c3840efbafda722492666497e8`, has completed exact-head GitHub Actions run [#412](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46829382492): **7/7 jobs successful**. API, Web (tests/lint/typecheck/build), Compose config, report-only dependency audit, Gitleaks, Docker image build and Compose smoke all succeeded. The audit log explicitly reports pip-audit with no known vulnerabilities and npm audit exit code 0 with no known vulnerabilities reported. The smoke log confirms DB, Redis, API, Web and Worker healthy, all four published host ports on `127.0.0.1`, Alembic at `0001_pg_extensions`, and connector simulation exit code 0.

Visible warnings remain: three npm ERESOLVE peer-dependency overrides involving ESLint 10.15.0 versus ESLint 9.39.5, and deprecated Recharts 2.15.4. No remediation is claimed.

This exact-head result does not validate subsequent documentation commits. The P1-A8 DB trust-boundary and broad runtime DML/default-privilege gap remain open; no database grant, role, policy, secret or deployment was changed. No local tests or browser acceptance are claimed. Keep PR #125 Draft pending the fresh exact-head CI run and independent review.


## Phase 0 / P1-A8 checkpoint — 02/12/2026 07:07 UTC

- PR #125 exact pre-checkpoint HEAD `b4c3cf97ff1477cf870359013dcee9d9520bd05e` passed run [#414](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46829815111), 7/7 jobs. pip-audit reported no known vulnerabilities; npm audit exit code 0 reported no known vulnerabilities. Compose smoke reported DB/Redis/API/Web/Worker healthy, published ports on `127.0.0.1`, Alembic at `0001_pg_extensions`, connector simulation exit code 0. ESLint peer-dependency ERESOLVE warnings and Recharts 2.15.4 deprecation remain visible.
- Draft PR [#126](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/126) adds the P1-A8 runtime DML source inventory, one file / 78 lines, on exact PR #122 base `a733c1d`. Commit `b9b04ed4dbecb6ae4ee55c52064d216119eb1555` is authored/committed by `BVDMANN`; exact-head run [#413](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46829712440) passed 11/11 jobs. The inventory is not an approved grant matrix and no permissions were changed.
- **Critical baseline correction:** main `d949c845` still uses `${POSTGRES_USER:-eii}` for API/Worker DB URLs and has no `db-bootstrap` or `migrate` service. The `eii_runtime` / `eii_migrator` split exists only on candidate #122, not main. This remains a Phase 0 / security release blocker even though loopback port bindings and Node 22 are on main.
- No local tests or browser acceptance claimed. No grants, roles, secrets, permissions, deployment or destructive changes.


## Exact-head CI closure — 02/12/2026 07:53 UTC

- PR #125 HEAD `a363dff2505832b4503526e7676a226b475469d4`: run [#416](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46830187552), **7/7 success**. API, Web, Compose, report-only audits, Gitleaks, Docker images and Compose smoke passed. Logs explicitly report pip-audit clean, npm audit exit 0/no known findings, services healthy, connector simulation exit 0 and published ports on `127.0.0.1`.
- PR #126 HEAD `0141a474f48d1e92625d11eb53983a6fba525c23`: run [#417](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46830214476), **11/11 success**, including PostgreSQL membership concurrency, first-admin bootstrap, isolated RLS prototype, Linux agent, API, Web, Docker, Compose, Gitleaks and report-only audits. Logs explicitly report pip-audit clean and npm audit exit 0/no known findings.
- Web install warnings remain unresolved and visible: three npm ERESOLVE peer-dependency overrides and deprecated Recharts 2.15.4. Do not treat successful CI as remediation.
- PR #126 remains Draft pending independent review of the source DML inventory. Its review list is empty; the #112 review text signed Ruby is recorded by GitHub as `BVDMANN`, not a separate Ruby account.
- Main remains at `d949c845704e5b56654eb6228d9729d02866715c`; runtime/migrator separation is candidate-only and not integrated into main. No grants, roles, RLS policies or secrets changed.

**Next acceptance:** independently review the inventory, then implement the DB-side authenticated tenant boundary and least-privilege runtime only after explicit owner approval for sensitive grants. Require real-table forged-GUC negative tests, valid user/agent flows, rollback/savepoint/pool tests, key rotation/revocation cases, migration upgrade/downgrade/re-upgrade and exact-head green CI.


## P1-A8 / demo acceptance checkpoint — 02/12/2026 09:26 UTC

### Design now recorded

Draft [PR #128 / ADR-0009](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/128) documents the HMAC-SHA-256 authenticated tenant/agent context design on exact candidate #122 HEAD `a733c1d92e0b88d5d27923189fbb412e6d2114c7`. Current PR HEAD is `109429fdfe8a527df8502869e10a681216ceb90a`, 5 ahead / 0 behind. Run [#422](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46850751977) passed 11/11 on previous HEAD `db2aac7`; current exact-head run [#426](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46851857114) is 9/11 with Docker and Compose smoke still in progress. The ADR maps the test-only prototype chain #75–#95 (runs #303/#304/#305/#306/#318/#324/#326/#327/#341/#342 all 10/10) but does not claim production implementation or independent review. The PR is documentation-only; no implementation or production-security approval is implied.

The older #84/#85 ADR-0009 describes an isolated advisory-lock prototype, not the application trust boundary. Reuse its passing savepoint and key-rotation test findings (#324/#326), but do not merge its divergent branch chain or retain two ADR-0009 decisions.

### Blocking implementation acceptance

Do not change runtime grants, default privileges, RLS policies, key stores, roles or ownership until the project owner explicitly approves the exact sensitive migration plan. After approval, the implementation must be one atomic, reviewable child of #122 and include:

- canonical Python/PostgreSQL HMAC test vectors, tenant/agent domain separation, versioned key IDs and fail-closed rotation;
- protected key storage and narrowly scoped NOLOGIN-owned `SECURITY DEFINER` functions with fixed search path and reviewed EXECUTE grants;
- RLS checks against current active user/membership/agent credential, not raw GUC presence;
- transaction-bound SQLAlchemy context and consistent 409 mapping;
- least-privilege table-by-table API/Worker grants based on the #126 inventory, no broad default DML, and explicit handling of the Worker (currently only `eii.healthcheck`, no database DML);
- positive, negative, tamper, cross-tenant SELECT/INSERT/UPDATE/DELETE, savepoint, rollback, pool reuse, key rotation and concurrent revocation tests on real application tables under the non-superuser runtime role;
- one Alembic head, upgrade/downgrade/re-upgrade, exact-head green CI and independent PostgreSQL/security review.

### Demo acceptance

Candidate #122 has API-backed dashboard, organisations, users/roles, infrastructure, audit and metrics pages; the frontend contract test protects the API/demo fixture boundary. The pages are not yet in main and no browser acceptance is recorded. Next demo lot must prove browser navigation, loading/empty/error states, real API requests and clear simulated-data labels; do not claim a deployed preview.

### Governance observation

GitHub reports main as unprotected with no required status checks. Do not change branch protection without explicit owner approval; record it as a release-governance decision.


### Main-baseline exact-head CI — PR #125 HEAD 4e852ca

Run [#425](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46851491296) completed **7/7 success** on exact HEAD `4e852ca2822431d5c290d8a4aff9124a1c561dc0`. API, Web, Compose config, report-only audits, Gitleaks, Docker and Compose smoke passed. pip-audit is clean; npm audit exits 0/no known findings. Three ERESOLVE peer overrides and Recharts 2.15.4 deprecation remain visible. The main-baseline smoke verifies loopback ports and only the `0001_pg_extensions` migration head; it does not add the candidate #122 runtime/migrator separation.


## P1-A8 — real application-table GUC bypass evidence (02/12/2026)

| Work item | Evidence / status | Acceptance still required |
|---|---|---|
| Direct tenant-GUC forgery under runtime role | **CONFIRMED FINDING** — PR #135 exact HEAD `c2091e2d341b8b8cd30f0e6ccb9d2627329237ab`, run [#438](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46941377941), 11/11 jobs; real application-table PostgreSQL step: 4 passed, including the direct `set_config` characterization | Do not interpret the passing characterization as a security pass; it proves tenant B can be read after direct GUC replacement in the same runtime transaction |
| DB-side authenticated tenant context | **BLOCKED for production** | Integrate the HMAC/transaction-marker design with real application tables, migrations, policies and SQLAlchemy transaction lifecycle; runtime cannot read the signing key or execute internal validation helpers |
| Negative security regression | **NOT YET IMPLEMENTED** | Invert/replace the characterization so the same direct-GUC attempt is denied under the actual non-superuser runtime login; retain valid user/agent flows, rollback/savepoint/pool, key rotation, revocation concurrency and REPEATABLE READ tests |
| Independent PostgreSQL/security review | **PENDING** | Reviewer must record exact SHA, SQL/functions reviewed, privileges, RLS behavior, transaction/pool tests and findings |

The #84–#95 HMAC/advisory-lock PR chain remains isolated fixture/ADR evidence. It is not production integration. No role, grant, policy, secret or deployment change is authorized by this status update.
