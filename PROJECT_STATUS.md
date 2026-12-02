# PROJECT_STATUS.md — Enterprise Infrastructure Intelligence

> **ÉTAT COURANT — 02/12/2026 (snapshot GitHub vérifié)**
>
> - **Main exact** : `d949c845704e5b56654eb6228d9729d02866715c`. La Phase 0 / P1-A0 est intégrée via PR [#119](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/119) (squash `522f6dd696ed8ffa875a6507deb8d5d98f63f535`), puis le statut post-fusion via PR [#123](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/123). Node 22, ports Compose loopback, images non-root, base Alembic et `cross-spawn@7.1.2` sont présents sur main.
> - **PR historiques #2/#3/#4** : leurs branches sont anciennes et divergentes. Les éléments Phase 0 déjà intégrés à main ne doivent pas être réintroduits en bloc ; tout delta utile doit être extrait depuis main et revu séparément.
> - **P1-A1 / auth / RBAC** : du code candidat existe hors main. La chaîne [#54](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/54) → [#59](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/59) → [#60](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/60) traite provisioning, invitations et statut des memberships ; [#61](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/61) linéarise les migrations invitations/assets. Run [#253](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46081515761) : 9/9 jobs success sur le HEAD documenté dans #61. Cette chaîne n'est pas intégrée à main.
> - **Dashboard / audit / inventaire** : les branches candidates [#61/#62/#63](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/61) et [#122](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/122) démontrent des parcours API-backed et des données persistées. Run [#256](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46082136999) : 9/9 sur la chaîne #63 ; run [#399](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46743554710) : 11/11 sur le HEAD #122. Aucun de ces lots n'est intégré à main. Les tests de contrat frontend sont source-level, pas une recette navigateur/DOM.
> - **P1-A8 — sécurité bloquante** : PR [#112](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/112) a reçu une revue technique publiée sous l'auteur GitHub `BVDMANN`, dont le corps se présente comme une revue Ruby ; l'identité GitHub nominative de Ruby n'est pas vérifiée. Le child [#124](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/124), HEAD `f177eb77446f2c3bd7071886920d110b639f4b23`, run [#405](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46760462209) : 11/11 jobs success. Il apporte uniquement le garde-fou helper-level digest/HTTP 409. Un SQL direct sous le rôle runtime peut encore appeler `set_config` : la frontière DB authentifiée, l'intégration SQLAlchemy transaction/pool et la réduction des grants restent non livrées.
> - **Dépendances** : sur le HEAD exact #124, `npm audit` est explicitement CLEAN (0 finding / 474 dépendances). Le job d'audit est report-only ; aucun résultat explicite `pip-audit` CLEAN n'est revendiqué ici.
> - **Déploiement et recette** : aucun preview/production relié au dépôt n'est confirmé. Aucun test navigateur complet n'est revendiqué. La CI verte ne vaut ni acceptation fonctionnelle ni qualification production.
>
> **Statut global** : Phase 0 intégrée à main ; Phase 1 partiellement développée et testée sur des branches candidates, mais pas encore convergée/intégrée à main. P1-A8 reste bloquant pour la garantie multi-tenant de production. Aucun déploiement n'est confirmé.
>
> Historique : l'audit initial du 25/11 et les sections ci-dessous restent conservés comme traces historiques ; les statuts courants ci-dessus les supersèdent.
>
## 1. État initial (audit du repository existant)

La PHASE 0 demandait d'abord un audit du repository existant. Résultat :

- **Aucun repository n'existait** pour ce projet dans `~/workspace` avant
  le 24/11/2026 (vérifié : `ls ~/workspace/enterprise-infrastructure-intelligence`
  → *No such file or directory*).
- **Conclusion de l'audit : greenfield total.** Rien à auditer, rien à
  migrer, rien à supprimer. Le projet part de zéro.
- Toutes les décisions de la spécification V3 s'appliquent donc sans
  contrainte d'existant.

## 2. Ce qui existe (créé pendant la PHASE 0)

| Catégorie | Contenu |
|---|---|
| Structure | Arborescence complète §6 : `apps/`, `services/`, `packages/`, `infrastructure/`, `docs/`, `tests/`, `scripts/`, `.github/workflows/` |
| Documentation | `PRODUCT_REQUIREMENTS.md`, `SYSTEM_ARCHITECTURE.md`, `TECHNICAL_SPECIFICATION.md`, `DATABASE_DESIGN.md`, `API_SPECIFICATION.md`, `CONNECTOR_SPECIFICATION.md`, `SECURITY_ARCHITECTURE.md`, `THREAT_MODEL.md`, `AI_GOVERNANCE.md`, `ADR_INDEX.md` + 5 ADR, `BACKLOG.md`, `ACCEPTANCE_TESTS.md`, `README.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md` |
| Backend (squelette) | FastAPI : `app/main.py` (`/health`, `/api/v1/health`), config par `pydantic-settings`, session SQLAlchemy, routeurs, `requirements.txt`, tests pytest (`test_health.py`) |
| Frontend (squelette) | Next.js App Router : `package.json`, `tsconfig.json` (strict), Tailwind, `app/layout.tsx`, `app/page.tsx` (états chargement / vide / erreur, **aucune donnée fictive**), client API, composant `ui/button` (shadcn/ui) |
| Worker (squelette) | Celery : `celery_app.py`, tâche `healthcheck` (réelle, pas de fausse donnée) |
| Connecteur (squelette) | Connecteur de **simulation** : implémente le contrat commun, données marquées `simulated: true` partout, bannière SIMULATION |
| Types partagés | `packages/shared-types` : `Organization`, `User`, `Resource`, `Alert`, `Incident`, etc. |
| Docker | `docker-compose.yml` (PostgreSQL 16, Redis 7, api, worker, web, connector-sim) + 4 Dockerfiles sous `infrastructure/docker/` (COPY corrigés pour le contexte racine — audit §10 ; images non-root + healthchecks api/web/worker — audit suite §11) + `.dockerignore` (`.env.local` / `.env.*.local` exclus — §11) |
| CI | `.github/workflows/ci.yml` : lint/typecheck/build web, lint/tests backend, scan secrets (gitleaks), validation `docker compose config` **+ build des 4 images Docker + smoke test `compose up` (healthchecks) + audit de dépendances (report-only) — §11** |
| Scripts | `scripts/check-env.sh` : vérification de l'environnement de dev |

## 3. Éléments validés (PHASE 0)

- [x] Structure du repository conforme à la §6 de la spécification.
- [x] Stack figée et documentée (ADR-0002) — aucune déviation.
- [x] Architecture Control Plane / Data Plane documentée (ADR-0001).
- [x] Modèle de données défini (§8 : 30+ entités, clés, index,
      contraintes, RLS envisagée — ADR-0005).
- [x] Contrats API `/api/v1` définis (conventions, erreurs, pagination,
      OpenAPI).
- [x] Contrat commun des connecteurs défini + connecteur de simulation.
- [x] Modèle de menace STRIDE rédigé.
- [x] Règles de gouvernance IA rédigées (module 10).
- [x] Backlog PHASE 1 priorisé (`BACKLOG.md`).
- [x] `docker-compose.yml` : syntaxe YAML validée (PyYAML 6.0.1).
- [x] Fichiers Python du squelette : syntaxe validée (`py_compile`).
- [x] `package.json` / `tsconfig.json` : JSON valides.
- [x] Workflow CI : YAML valide.
- [x] Backend squelette testé : pytest **3 passed**, `ruff check` OK,
      `ruff format --check` OK (après correction de `app/core/config.py`).
- [x] API squelette vérifiée en live (uvicorn local) : `/health` et
      `/api/v1/health` répondent, OpenAPI expose les 2 routes.
- [x] Connecteur de simulation exécuté : health ok, sync 3 ressources,
      2 métriques — tout marqué `simulated: true`.
- [x] Worker Celery vérifié : tâche `eii.healthcheck` exécutée en local.
- [x] Frontend squelette testé : `tsc --noEmit` 0 erreur, ESLint OK,
      `npm run build` réussi (Next.js 14.2.35, 4 pages statiques).
- [x] Aucun secret en clair dans le repository (vérifié par recherche
      de motifs `password|secret|token|api_key` hors placeholders
      documentés `change_me` / `${VAR}` ; re-vérifié pendant l'audit).
- [x] CI GitHub Actions verte sur l'arborescence complète : dernier run
      (HEAD `076535c`) 4/4 jobs réussis (audit §10).
- [x] `docker compose config` validé (Compose v5.8.0, 24/11).
- [x] Fichiers annoncés vérifiés contre le dépôt réel : 81/81 présents
      (arborescence distante == fichiers locaux, audit §10).

## 4. Éléments manquants (à construire en PHASE 1+)

- Authentification OIDC réelle + RBAC (squelette uniquement, aucune
  session réelle en PHASE 0).
- Migrations Alembic (configuration présente, aucune migration créée).
- Tous les modules métier (dashboard, Infrastructure Manager, Proxmox,
  Linux, Monitoring, Alerting, Incidents, Automation, IA, Coûts,
  Rapports, Admin SaaS, Billing, site commercial).
- Connecteurs réels Proxmox / Debian / AWS (simulation uniquement).
- VictoriaMetrics / Prometheus (non déployés en PHASE 0).
- Tests d'isolation multi-tenant (squelettes seulement).
- Documentation : `OPERATIONS_GUIDE.md`, `COMPLIANCE_MATRIX.md`,
  `DEPLOYMENT_GUIDE.md`, `DATA_RETENTION_POLICY.md`, `DISASTER_RECOVERY.md`,
  `UX_SPECIFICATION.md` — à rédiger en PHASE 1 (listés §19).
- Aucun déploiement (dev, staging, production).

## 5. Vérification de l'environnement de dev (VM, 24/11/2026)

| Outil | Version observée | Statut |
|---|---|---|
| Node.js | v24.22.1 | ✅ (requis : 20+) |
| npm | 10.9.4 | ✅ |
| Python | 3.12.3 | ✅ (requis : 3.12) |
| pip | 24.0 | ✅ |
| git | 2.43.0 | ✅ |
| PyYAML | 6.0.1 | ✅ (validation YAML locale) |
| **Docker** | **29.1.3 + Compose v5.8.0** (installés le 24/11 23h10) | ✅ installé — ⚠️ daemon `dockerd --bridge=none --iptables=false` : bridge impossible dans cette VM (sandbox sans CAP_NET_ADMIN) |
| podman | absent | — (alternative non installée) |

### Limites Docker dans cette VM (audit du 24/11 au soir)

Docker est installé depuis le 24/11 23h10 (29.1.3 + Compose v5.8.0),
mais cette VM (sandbox) bloque la création de réseaux :

- `docker compose up` **ne peut pas être exécuté ici** : le daemon
  tourne avec `--bridge=none --iptables=false` (le sandbox refuse
  iptables/netlink, pas de CAP_NET_ADMIN) ; la création du réseau
  bridge de Compose échoue.
- Le **build des images n'a pas pu être testé ici** : le daemon ne
  parvient pas à joindre Docker Hub (`TLS handshake timeout` vers
  `registry-1.docker.io`, malgré un proxy fonctionnel en shell ;
  daemon redémarré avec un token proxy frais — même échec).
- En revanche, l'audit a trouvé et corrigé une **incohérence réelle**
  (voir §10) : les 4 Dockerfiles utilisaient des chemins COPY relatifs
  au dossier du service, alors que `docker-compose.yml` utilise le
  contexte racine — les builds auraient échoué à l'étape COPY.
- **Action requise avant PHASE 1** : exécuter
  `docker compose up --build` sur une machine avec un Docker complet
  (bridge fonctionnel + accès Docker Hub), puis consigner le résultat.
  La CI GitHub (dernier run vert) valide déjà lint/tests/build web/
  compose config à chaque push.

## 6. Tests exécutés (résultats réels, 24/11/2026 — re-exécutés à l'identique pendant l'audit du soir)

| Test | Commande | Résultat |
|---|---|---|
| Syntaxe Python (squelettes) | `python3 -m py_compile` sur tous les `.py` | ✅ OK |
| Validation YAML compose | `yaml.safe_load(docker-compose.yml)` (PyYAML 6.0.1) | ✅ OK |
| Validation YAML CI | `yaml.safe_load(.github/workflows/ci.yml)` | ✅ OK |
| JSON web | `json.load` sur `package.json`, `tsconfig.json`, `.eslintrc.json` + 2 `package.json` de packages | ✅ OK |
| Recherche de secrets | `grep -R` motifs sensibles (hors placeholders) | ✅ aucun secret réel (uniquement `change_me_dev_only`) |
| `pytest` backend | venv + `pip install -r requirements.txt` + `pytest tests -q` | ✅ **3 passed** en 0,49 s à l'audit (0,62 s en PHASE 0 ; 1 warning bénin : dépréciation pytest-asyncio + starlette BlockingPortal) |
| `ruff check` backend | `ruff check app tests` | ✅ All checks passed |
| `ruff format --check` backend | `ruff format --check app tests` | ✅ OK après reformatage de `app/core/config.py` (1 fichier corrigé, sans changement de comportement) |
| API live (uvicorn, port 8123) | `curl /health`, `/api/v1/health`, `/openapi.json` | ✅ `{"status":"ok"}` ; `{"status":"ok","api_version":"v1"}` ; OpenAPI liste les 2 routes |
| Connecteur de simulation | `python -m app.main` | ✅ Exécuté : health ok, sync 3 ressources vues/ajoutées, 2 métriques, tout marqué `simulated: true` |
| Worker Celery | import `celery_app` + `healthcheck.apply()` local | ✅ `{'status': 'ok', 'worker': 'eii_worker'}` |
| `npm install` (web) | `npm install` dans `apps/web` | ✅ Terminé (Next.js 14.2.35 installé) |
| `tsc --noEmit` (web) | `npx tsc --noEmit` | ✅ 0 erreur |
| `next lint` (web) | `npx next lint` | ✅ No ESLint warnings or errors |
| `npm run build` (web) | `npm run build` | ✅ Compiled successfully ; 4 pages statiques générées ; route `/` = 96,8 kB first load |
| `docker compose up --build` | — | ❌ **non exécutable dans cette VM** : pas de réseau bridge (sandbox, voir §5) — à exécuter sur une machine Docker normale |
| Build des images Docker | `docker build --network=host` (api) | ❌ **non testé** : pull Docker Hub impossible depuis le daemon de cette VM (`TLS handshake timeout` vers `registry-1.docker.io`) |
| `docker compose config` | `docker compose config --quiet` (Compose v5.8.0) | ✅ OK — fichier valide, chemins des 4 Dockerfiles résolus |
| CI GitHub Actions | 33 runs sur main (API GitHub) | ✅ **exécutée** : runs 1–29 en échec (arborescence incomplète pendant le téléversement par lots) ; runs 30–33 **succès** ; dernier run (HEAD `076535c`) 4/4 jobs verts (gitleaks, API, Web, Compose) |
| Audit fichiers vs dépôt | arborescence distante (API GitHub) vs fichiers locaux | ✅ **81/81 fichiers présents**, identiques, HEAD `076535c` |
| Dockerfiles vs compose | lecture des 4 Dockerfiles + `docker-compose.yml` | ❌ **incohérence trouvée** : COPY relatifs au dossier du service vs contexte racine — corrigée dans la PR d'audit (voir §10) |
| Tests e2e Playwright | — | ⏸️ Squelette présent, spec `dashboard.spec.ts` en `test.skip` (requiert web + api via docker compose) |
| Tests d'isolation multi-tenant | — | ⏸️ Squelette présent (`tests/security/test_tenant_isolation.py`, 2 tests `skip`, PHASE 1) |

## 7. Risques identifiés

| # | Risque | Gravité | Mitigation |
|---|---|---|---|
| R1 | `docker compose up` non testé (VM sandbox sans bridge ; pull Hub impossible) → l'environnement de référence n'est pas testé de bout en bout | **Haute** | Docker installé le 24/11 ; valider `docker compose up --build` sur une machine Docker normale avant de démarrer le MVP |
| R2 | Périmètre très large (15 modules) → tentation de tout coder d'un coup | Haute | Phases strictes ; PHASE 1 = MVP seulement (voir BACKLOG.md) |
| R3 | Données simulées confondues avec des données réelles | Moyenne | Marquage `simulated: true` obligatoire ; UI : badge SIMULÉ ; interdiction de présenter la simulation comme réelle |
| R4 | Multi-tenancy ajouté après coup | Haute | Isolation dès la PHASE 1 (tests d'isolation obligatoires, RLS évaluée — ADR-0005) |
| R5 | Secrets / credentials Proxmox & AWS demandés trop largement | Moyenne | Comptes dédiés, permissions minimales, lecture seule d'abord (§7 modules 3-5) |
| R6 | IA avec accès libre à l'infrastructure | Haute | Moteur de politiques déterministe obligatoire avant toute action proposée par l'IA (AI_GOVERNANCE.md) |
| R7 | Conformité (RGPD, NIS2, SecNumCloud…) affirmée sans preuve | Moyenne | Ne jamais prétendre une certification ; matrice de conformité à rédiger en PHASE 1 |
| R8 | Dépendance aux fournisseurs IA externes (données clients) | Moyenne | Par défaut : pas d'entraînement sur données clients ; transmission minimisée et documentée |

## 8. Prochaines tâches (ordre)

1. **Validation humaine de cet audit PHASE 0** (PR `audit/phase-0` :
   corrections Dockerfiles + `.dockerignore` + ce document + `BACKLOG.md`).
2. `docker compose up --build` vert sur une machine Docker normale
   (Docker déjà installé sur la VM d'audit ; non testable ici, voir §5).
3. PHASE 1 — MVP : auth OIDC + organisations + RBAC, dashboard,
   Infrastructure Manager, connecteur de simulation, connecteur Proxmox
   lecture seule, connecteur Debian lecture seule, Monitoring Center,
   audit de base, tests (voir `BACKLOG.md`).
4. Rédiger les documents manquants du §19 au fur et à mesure.

## 9. Statuts utilisés

`TODO` · `IN_PROGRESS` · `BLOCKED` · `IN_REVIEW` · `TESTED` · `ACCEPTED` ·
`DEPLOYED` — avec la distinction obligatoire : développé ≠ testé ≠
accepté ≠ déployé ≠ prêt pour la production.

## 10. Résultats de l'audit PHASE 0 (24/11/2026, soir)

Audit ordonné avant toute PHASE 1. Méthode : arborescence distante via
l'API GitHub, re-exécution locale de tous les tests, lecture des 4
Dockerfiles et de `docker-compose.yml`, analyse des 33 runs CI.

| # | Point audité | Résultat |
|---|---|---|
| 1 | Fichiers annoncés vs dépôt réel | ✅ 81/81 présents, identiques aux fichiers locaux (HEAD `076535c`) |
| 2 | Cohérence PROJECT_STATUS.md / BACKLOG.md | ❌ 7 affirmations obsolètes corrigées (Docker, CI, P1-01, nom personnel) |
| 3 | GitHub Actions | ✅ dernier run 4/4 jobs verts ; 29 premiers runs en échec expliqués (arborescence incomplète pendant le téléversement) |
| 4 | Dockerfiles / compose | ❌ COPY incompatibles avec le contexte racine — corrigés (voir ci-dessous) |
| 5 | Présence frontend / backend / worker / connecteur | ✅ tous présents (fichiers clés vérifiés un par un) |
| 6 | Tests déclarés | ✅ tous re-exécutés pendant l'audit, résultats identiques |

### Corrections appliquées (PR `audit/phase-0`)

1. **4 Dockerfiles** (`infrastructure/docker/`) : chemins COPY rendus
   relatifs à la racine du dépôt (contexte de `docker-compose.yml`).
   Avant, `COPY requirements.txt .` / `COPY app ./app` /
   `COPY package.json ...` / `COPY . .` supposaient le dossier du
   service comme contexte — ces fichiers n'existent pas à la racine,
   les builds auraient échoué à l'étape COPY.
2. **`.dockerignore`** : `node_modules` → `**/node_modules`,
   `.next` → `**/.next` (les motifs sans `**/` ne s'appliquent qu'à
   la racine ; le contexte de build envoyé mesurait 409,6 Mo, soit
   `apps/web/node_modules` presque entier).
3. **Ce document (§5, §6, §7, §8)** : Docker installé, CI exécutée et
   verte, cause réelle de l'impossibilité de `compose up`, retrait du
   nom personnel (dépôt désormais public).
4. **`BACKLOG.md`** : Docker et CI passés à leurs statuts réels,
   P1-01 reformulée (Docker installé ; reste `compose up` à valider).

### Round 2 — revue technique indépendante (25/11/2026)

Revue de Randy : CI verte (4/4 jobs), 2 points corrigés dans la PR :

1. **`web.Dockerfile` : `npm install` → `npm ci`** (installation reproductible, lockfile désormais obligatoire). Vérifié localement : `npm ci` exit 0 (435 packages, 24 s), puis `npm run build` OK.
2. **Worker : commande de démarrage harmonisée.** `docker-compose.yml` surchargeait avec `celery -A app.celery_app worker`, le CMD de l'image dit `celery -A app.celery_app.celery_app worker`. **Les deux formes ont été testées en live : elles démarrent le worker avec la bonne application `eii_worker`** (la forme courte marche via le balayage d'instance de Celery 5.4, mais elle est implicite). Retenu : la forme explicite comme seule source de vérité (CMD de l'image) ; le `command:` est retiré de `docker-compose.yml`. `docker compose config` OK après la modification.

Autres vérifications du 25/11 : chemins COPY des 4 Dockerfiles tous existants ; tests locaux re-exécutés (pytest 3 passed, ruff OK, tsc 0, build web OK, API live OK, sim OK, worker OK).

### Non testé (honnêtement)

- Build des images Docker : pull Docker Hub impossible depuis le daemon
  de cette VM (`TLS handshake timeout`).
- `docker compose up --build` : pas de réseau bridge dans cette VM
  (sandbox sans CAP_NET_ADMIN).
- Les deux sont à valider sur une machine Docker normale ou via la CI
  (qui tourne déjà à chaque push).
- **Précisions du 25/11 :** la VM a été remplacée entre le 24/11 et le 25/11 (Docker avait disparu) ; Docker 29.1.3 + Compose v5.8.0 réinstallés le 25/11, daemon `--bridge=none --iptables=false`. Build `api` tenté le 25/11 : échec étape 1/10 (pull `python:3.12-slim`, TLS handshake timeout vers `registry-1.docker.io`). **Mesure directe :** contexte de build **568,5 Mo** avec l'ancien `.dockerignore` contre **572,9 kB** avec le corrigé (~1000× de moins).

## 11. Audit suite — instruction ChatGPT du 25/11 (PR #2)

Audit ordonné par ChatGPT (commentaire PR #2, 25/11 10h41, via ChatGPT Codex
Connector) : vérifier l'état réel de la PR et de `main`, ajouter les
validations CI manquantes, compléter `.dockerignore`, vérifier versions et
dépendances, produire un audit sécurité concret, publier les résultats ici et
dans `BACKLOG.md`, ouvrir une **PR distincte** pour les corrections (sans
fusionner dans `main`). Rapport complet :
`docs/security/SECURITY_AUDIT_2026-11-25.md`.

### État réel vérifié

- **PR #2 : Open, non fusionnée** — 6 commits, tête `ec7c797`, base `main`
  `076535c`, `mergeable_state: clean`. **Main HEAD : `076535c`** (« Phase 0 :
  fondations — worker Celery », 24/11 22h05).
- **Écarts relevés dans la description de la PR #2** (à corriger avant fusion) :
  « PYTHONPATH corrigé » — faux (zéro occurrence de `PYTHONPATH` dans le code,
  le diff ne change que les COPY) ; « GET /v1/assets, POST /v1/simulate 200 » —
  faux (l'API n'expose que `GET /health` et `GET /api/v1/health`) ;
  chemins de tests inexacts (le seul fichier est
  `apps/api/tests/test_health.py`, 3 tests — le nombre est correct, les chemins
  non) ; affirmation sur `.dockerignore` inexacte (les motifs existaient déjà
  à la racine, le problème était l'absence de `**/`).

### Corrections apportées (PR distincte, non fusionnée)

1. **CI — job `docker-build`** : build des 4 images Docker à chaque push/PR
   (les builds n'avaient jamais été exécutés nulle part ; les runners GitHub
   ont un accès Docker Hub complet, contrairement à cette VM).
2. **CI — job `compose-smoke`** : `docker compose up -d --build`, attente des
   healthchecks api/web/worker, vérification `GET /health`, `GET /` web,
   `celery inspect ping`, exit code 0 du connecteur-sim (one-shot), puis
   `docker compose down -v`.
3. **CI — job `security-audit` (report-only)** : `pip-audit` sur les 4 fichiers
   de requirements + `npm audit --audit-level=high` (en `continue-on-error` :
   les vulnérabilités connues sont signalées sans bloquer la PR — les
   corrections sont planifiées, voir ci-dessous).
   **Correctif déclencheur (25/11 11h04) :** la PR #3 n'avait AUCUN check car
   le workflow ne se déclenchait que sur main/develop — `pull_request:` est
   désormais sans filtre de branche (toute PR obtient la CI).
4. **Conteneurs non-root** : `USER app` (images Python) / `USER node` (web),
   vérifié en CI (`id -u` ≠ 0 pour les 4 images).
5. **`--reload` retiré** du CMD de l'image API (outil de dev, pas dans l'image
   livrée).
6. **Healthchecks ajoutés** : api (`/health` via urllib), web (`/` via wget),
   worker (`celery inspect ping`) ; `connector-sim` exempté (one-shot, exit 0).
7. **`.dockerignore`** : `.env.local` et `.env.*.local` ajoutés
   (`.env.example` reste inclus).
8. **Split des requirements API** : `requirements.txt` = exécution uniquement
   (pytest/ruff déplacés vers `requirements-dev.txt`) — l'image Docker ne
   contient plus les outils de dev.

### Audit sécurité (résumé — détail dans `docs/security/SECURITY_AUDIT_2026-11-25.md`)

- **Secrets :** aucun secret réel (gitleaks vert, grep vérifié) ; placeholders
  dev uniquement ; `.env` exclu du contexte ; aucun vrai `.env` dans le dépôt.
- **Dépendances Python (`pip-audit`, 25/11) : 8 vulnérabilités uniques** —
  starlette 0.41.3 (7, transitive de FastAPI 0.115.6 qui exige
  `starlette<0.42.0`) et pytest 8.3.4 (1, dev-only). Surface exploitable
  actuelle limitée (2 endpoints health) ; correction = montée FastAPI à
  planifier en lot dédié (pas de patch silencieux). Worker + connecteur :
  aucune vulnérabilité connue.
- **Smoke test compose :** run #39 : worker sorti avec le code 1, cause
  inconnue (le script mourait avant d'afficher les logs) ; run #42 :
  **cause trouvée — `ModuleNotFoundError: No module named 'packaging'`**
  (le transport Redis de kombu importe `packaging.version`, paquet absent de
  l'image worker). **Correctif : `packaging==26.4` ajouté à
  `services/worker/requirements.txt` et `apps/api/requirements.txt`**
  (l'API installe aussi Celery) ; reproduit et vérifié en local dans un venv
  propre (sans packaging → même erreur ; avec → worker prêt). Run #46 :
  packaging validé (worker démarre, tâche enregistrée) mais **nouvel échec :
  `kombu.exceptions.VersionMismatch` — le transport Redis exige redis-py
  >= 6.1.0, le projet épinglait 5.2.1**. **Correctif : `redis==6.1.0`**
  (minimum exigé, 0 vulnérabilité connue per pip-audit) dans les deux
  requirements ; vérifié en local (5.2.1 → VersionMismatch ; 6.1.0 → la
  porte de version passe, seule erreur = pas de serveur Redis local, normal).
  Nouveau run CI en attente.
- **Dépendances Node :** `npm audit` **exécuté en CI** (run #39, PR #3,
  25/11 11h06) : **7 vulnérabilités (1 moderate, 5 high, 1 critical)** —
  glob (high), minimatch (moderate), next ≤ 16.3.0-preview.10 (**critical**,
  26 avis dont RCE non authentifiée), postcss ≤ 8.5.22 (high), zod < 4.6.6
  (high) ; correctifs = breaking changes (next 16.4.6, zod 4.6.7) — montée
  majeure à planifier en lot dédié, pas de patch silencieux. `npm outdated` :
  aucune dépendance en retard dans les plages déclarées.
- **Versions :** Python 3.12, Node 20 (LTS jusqu'en avril 2026 — passage en
  Node 22 à planifier ; ESLint 8 en fin de vie).
- **Authentification / isolation multi-tenant / journal d'audit : non
  implémentés** (par conception, PHASE 0) — contrôles à construire en PHASE 1
  (P1-02, P1-04, P1-14, P1-12), pas des failles présentes.
- **CORS :** restrictif par défaut (`localhost:3000`), `allow_credentials=True`
  à surveiller à chaque origine ajoutée. **CSRF :** non applicable (pas de
  sessions). **Entrées :** les 2 endpoints ne prennent aucun paramètre.
  **Logs :** défaut uvicorn, aucun secret vérifié. **`/docs` et
  `/openapi.json`** exposés (dev OK, à restreindre avant exposition publique).
  **Ports 5432/6379/8000/3000** désormais liés à `127.0.0.1` ; assertion CI active (run #54).

### Limites explicites

- Le build des 4 images et le smoke test `compose up` sont désormais
  **validés par la CI GitHub (run #54)** : les services démarrent et passent
  leurs healthchecks. La VM d'audit locale conserve ses limites réseau ; la
  confirmation sur le poste de développement reste à consigner (P1-01).
- `npm audit` reste bloqué localement par le proxy, mais a été exécuté en CI
  (run #54) : 7 vulnérabilités détectées ; le job reste report-only.
- Le runtime Web Node 22 est migré et testé (run #54). La montée Next 16 /
  React 19 / ESLint 10 et la montée FastAPI/Starlette restent des lots dédiés,
  à exécuter avec re-tests et sans mise à niveau majeure automatique.


## 12. Revalidation de la revue — 25/11/2026

**HEAD vérifié :** `15ad9b9050c1fe08687e8d7cc47a6a4f756426d4` — **CI run #54**.

- **Compose / ports :** DB 5432, Redis 6379, API 8000 et Web 3000 sont publiés uniquement sur `127.0.0.1`. Le job `compose-validate` vérifie automatiquement le JSON rendu et confirme cette contrainte.
- **Node 22 :** `infrastructure/docker/web.Dockerfile` utilise `node:22-alpine` dans ses trois stages ; les deux jobs `setup-node` utilisent Node 22. `npm ci`, lint, typecheck, build Web et build de l'image Web réussis.
- **Images Docker :** les quatre images sont construites ; contrôle non-root réussi (API uid 999, Web uid 1000, Worker uid 999, connecteur uid 999).
- **Compose smoke :** API, Web et Worker healthy ; endpoints API/Web vérifiés ; connecteur de simulation terminé avec exit code 0 ; ports hôte observés sur 127.0.0.1.
- **API / secrets :** lint, format, pytest et gitleaks réussis.
- **Audit dépendances :** job report-only terminé avec succès, mais les commandes d'audit ont trouvé des vulnérabilités : pip-audit 16 occurrences / 8 avis uniques (Starlette 0.41.3, pytest 8.3.4) ; npm audit 7 vulnérabilités (1 moderate, 5 high, 1 critical). Les étapes restent en `continue-on-error: true` ; le statut vert ne signifie pas absence de vulnérabilités.
- **PR #2 :** description corrigée pour retirer les affirmations non vérifiées. PR #2 et PR #3 restent ouvertes et non fusionnées.
- **Avertissement CI restant :** les actions GitHub `checkout@v4`, `setup-node@v4` et `setup-python@v5` émettent encore un avertissement de runtime Node 20 forcé vers Node 24. Le runtime applicatif Web est bien Node 22.

### Suite proposée

1. Mettre à niveau FastAPI/Starlette dans un lot dédié avec tests de compatibilité.
2. Mettre à jour les versions des actions GitHub dans un lot CI séparé.
3. Préparer Phase 1 par sous-lots : migrations Alembic, organisations/membres, sessions/OIDC, RBAC, isolation multi-tenant, audit log.
4. La validation Compose sur un poste de développement Docker normal reste à consigner ; la CI hébergée a validé le build et le smoke test.


## 13. Phase 1 — P1-A0 Fondation Alembic (25/11/2026)

**PR #4 :** https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/4  
**Branche :** `phase1/p1-a0-alembic-foundation` (empilée sur PR #3)  
**Run CI #64 :** tous les jobs sont terminés avec succès ; le job de dépendances reste report-only. Le run #64 revalide aussi le cycle Alembic upgrade → downgrade base → nouvel upgrade sur PostgreSQL 16.

- Révision initiale `0001_pg_extensions` ajoutée : installe `citext`, sans table métier.
- `env.py` compare les types lors des migrations offline/online.
- Deux tests structurels Alembic ajoutés ; résultat API : **5 passed, 1 warning** (avertissement de configuration pytest-asyncio).
- Smoke PostgreSQL 16 : `alembic upgrade head` → `0001_pg_extensions (head)`, extension `citext` présente, `alembic downgrade base`, nouvel upgrade vers `head` — réussite.
- Le downgrade conserve volontairement l'extension PostgreSQL partagée pour éviter de la supprimer si d'autres objets l'utilisent.
- Les quatre images Docker, le build Web Node 22, Compose smoke, gitleaks et la validation des ports loopback sont verts.
- Aucun endpoint métier, table d'organisation, mécanisme d'authentification ou secret réel n'a été ajouté.

**Statut :** PR #4 est ouverte, non-draft et non fusionnée (état GitHub vérifié). Elle est prête pour revue. Prochain sous-lot prévu : P1-A1 organisations, utilisateurs et memberships, avec contraintes d'unicité et tests négatifs avant toute route métier.


## 14. P1-A8 prototype evidence and production integration boundary — 02/12/2026

A wider branch/PR audit found an existing **test-only PostgreSQL prototype chain** that must be distinguished from the production tenant-context implementation:

| PR | Branch HEAD | Scope | Exact-head CI |
|---|---|---|---|
| [#84](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/84) | `d297694bf83ff266374c8b307cca0c61a2ef3ff0` | HMAC-derived advisory transaction marker, savepoint RELEASE/ROLLBACK semantics; test fixture + ADR-0009 | [#324](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46234489455), 10/10 |
| [#85](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/85) | `aaa0f6967c7cfd66953a68fb497f8e21c38dd2b4` | Serialize context-key rotation with a transaction-held row lock; test fixture + ADR-0009 | [#326](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46268165225), 10/10 |
| [#86](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/86) | `cdf88fb5ed584407bdc06d284620ec6d4dec4605` | Explicit PostgreSQL READ ONLY failure contract (SQLSTATE 25006); test fixture + ADR-0009 | [#327](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46281340506), 10/10 |
| [#94](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/94) | `8c89eaeadc53d6b99e10ef3729041b784eeea9b7` | Serialize context validation against session/org/user/membership revocation; test fixture + ADR-0009 | [#341](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46318097591), 10/10 |
| [#95](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/95) | `a1c71dfd28a7e63e7438ad0b7cba3654462048e1` | REPEATABLE READ snapshot/revocation contract; test fixture + ADR-0009 | [#342](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46324055922), 10/10 |

All five PRs were verified Draft/open/unmerged. No formal review submission is recorded on #84, #85, #86, #94 or #95. Their changes exercise the isolated PostgreSQL fixture and document ADR-0009; they do **not** install the authenticated context into production migrations/RLS policies, the SQLAlchemy transaction manager, or runtime grants. Their green CI is evidence for the prototype tests only.

The prototype chain is not a small port onto the API-backed integration candidate: comparisons against #122's exact HEAD `a733c1d92e0b88d5d27923189fbb412e6d2114c7` show #84 at 132 commits ahead / 73 behind, #94 at 141 ahead / 73 behind, and #95 at 143 ahead / 73 behind. Do not merge or cherry-pick the chain wholesale.

Production-side helper work remains separate:
- [#112](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/112) provides a transaction-level Python helper guard, but its recorded independent review identifies direct SQL `set_config` as a tenant-isolation bypass and broad runtime grants as a separate issue.
- [#124](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/124), HEAD `f177eb77446f2c3bd7071886920d110b639f4b23`, passed exact-head CI [#405](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46760462209), 11/11. It adds agent lookup digest immutability, HTTP 409 mapping and the patched `cross-spawn@7.1.2` lockfile entry. It still does not prevent arbitrary runtime SQL from changing GUCs.

**Current security status:** P1-A8 remains blocked for production tenant isolation. The HMAC/marker direction is a prototype/design input, not a deployed trust boundary. ADR-0009 has already been updated on the #84–#95 prototype chain; the next deliverable is an atomic production integration based on #122's exact application/migration baseline, including DB functions and policies, transaction-bound API context, minimal grants, key provisioning/rotation, and negative tests on real application tables under the runtime role.

Attribution is limited to GitHub records: the commits and comments on these PRs are recorded under `BVDMANN`. Text signed “Ruby” or published “for Ruby” does not establish a separate GitHub login; no distinct Ruby account is verified in these records.

## 15. Exact-head CI validation for documentation PR #125 — 02/12/2026 04:13 UTC

PR [#125](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/125) remains open and Draft. Its exact current HEAD is `3b04ccf3aa0897c4b26140b26c7bae3b17d339ad` (5 commits ahead, 0 behind `main` at `d949c845704e5b56654eb6228d9729d02866715c`).

GitHub Actions run [#409](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46807996875) completed **success, 7/7 jobs** on that exact HEAD:
- API lint / tests — success.
- Web tests / lint / typecheck / production build — success.
- Compose configuration validation — success.
- Dependency audit (report-only) — success.
- Gitleaks — success.
- Four Docker image builds — success.
- Compose smoke / health checks — success.

The exact run's audit log explicitly reports pip-audit: **No known vulnerabilities found**, and npm audit: **exit code 0, no known vulnerabilities reported**. The report-only job distinguishes findings from tooling/runtime errors; a successful job is not used as a substitute for reading those audit results.

Warnings remain visible in the Web job: three npm ERESOLVE peer-dependency override warnings involving ESLint 10.15.0 and the peer's ESLint 9.39.5 expectation, plus the deprecation notice for Recharts 2.15.4 (v3 migration recommended). They are not fixed by this documentation change and are not hidden.

No application code, migrations, dependency manifests, workflows, secrets, permissions, or deployment configuration changed in this validation update. No local test run or browser acceptance is claimed. PR #125 remains Draft pending independent factual/technical review; no merge or deployment is requested.


## 16. Exact-head CI validation for documentation PR #125 — 02/12/2026 06:09 UTC

PR [#125](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/125) remains open and Draft. Exact HEAD before this checkpoint: `c31ebdec1513d3fe6b2010fc1891b30b7e3114d9`, 7 commits ahead / 0 behind `main` at `d949c845704e5b56654eb6228d9729d02866715c`.

GitHub Actions run [#410](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46814282037) completed **success, 7/7 jobs** on that exact HEAD:
- API lint / format / tests — success (5 tests passed in the API job).
- Web tests / lint / typecheck / production build — success.
- Compose configuration and loopback-port assertions — success.
- Dependency audit (report-only) — success; its log explicitly says pip-audit found no known vulnerabilities and npm audit exited 0 with no known vulnerabilities reported.
- Gitleaks — success.
- Four Docker images built; non-root checks — success.
- Compose smoke — success: DB, Redis, API, Web and Worker healthy; API health endpoint passed; Alembic downgrade produced zero version rows followed by a successful upgrade; connector simulation exit code 0; DB/Redis/API/Web host ports shown on 127.0.0.1.

The earlier in-progress runner state and `404 BlobNotFound` log-fetch response are superseded by the completed job records; no root cause is inferred. Visible warnings remain: npm ERESOLVE peer-dependency overrides, deprecated Recharts 2.15.4, and Node deprecation notices for `punycode` and `url.parse()`. They are not hidden or claimed fixed.

This is documentation-branch CI only. No application code, migrations, grants, secrets, permissions, deployment or merge changed. No local test run or browser acceptance is claimed. PR #125 remains Draft pending independent factual/technical review.

## 17. Exact-head CI validation for documentation PR #125 — 02/12/2026 06:13 UTC

The exact pre-checkpoint HEAD `b57a9978f974a1222171c29a72843f7b89309b39` was validated by GitHub Actions run [#411](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46822663911): **completed successfully, 7/7 jobs**.

- API lint/tests — success.
- Web tests/lint/typecheck/production build — success.
- Compose config validation — success.
- Dependency audit (report-only) — success; the exact job log explicitly reports pip-audit `No known vulnerabilities found` and npm audit exit code `0` / `No known vulnerabilities were reported`.
- Gitleaks — success.
- Docker images build — success.
- Compose smoke — success. The log shows DB, Redis, API, Web and Worker healthy; DB/Redis/API/Web published ports bound to `127.0.0.1`; Alembic upgrade to `0001_pg_extensions`; connector simulation exit code `0`; no error/failure lines in the retrieved smoke log.

The Web job still emits three npm ERESOLVE peer-dependency override warnings (ESLint 10.15.0 versus peer expectation ESLint 9.39.5) and the deprecation warning for Recharts 2.15.4. These remain unresolved and visible. The earlier Node `punycode` / `url.parse()` notices were present in prior runs; this checkpoint does not claim they are fixed.

This validates only the exact documentation HEAD `b57a997`, not the documentation commits added after this checkpoint. No application code, migration, workflow, dependency, grant, role, secret, permission, deployment, or destructive operation changed. No local test run or browser acceptance is claimed. PR #125 remains Draft pending a fresh exact-head CI run and independent factual/technical review; no merge or deployment is requested.


## 18. Exact-head CI validation for documentation PR #125 — 02/12/2026 07:04 UTC

The exact HEAD `5bc17b7a6660e3c3840efbafda722492666497e8` was validated by GitHub Actions run [#412](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46829382492): **completed successfully, 7/7 jobs**.

- API lint/tests — success.
- Web tests/lint/typecheck/production build — success.
- Compose configuration — success.
- Dependency audit (report-only) — success; exact log: pip-audit `No known vulnerabilities found`; npm audit exit code `0`, `No known vulnerabilities were reported`.
- Gitleaks — success.
- Docker images build — success.
- Compose smoke — success. The log shows DB, Redis, API, Web and Worker healthy; published DB/Redis/API/Web ports on `127.0.0.1`; Alembic expected/actual revision `0001_pg_extensions`; connector simulation exit code `0`.

Visible Web warnings remain: three npm ERESOLVE peer-dependency overrides involving ESLint 10.15.0 versus the peer expectation ESLint 9.39.5, and deprecated Recharts 2.15.4. No remediation is claimed.

This validates the exact pre-checkpoint HEAD `5bc17b7`, not the documentation commits added after this checkpoint. No application code, migrations, workflow, dependency, grant, role, secret, permission, deployment, or destructive operation changed. No local test run or browser acceptance is claimed. PR #125 remains Draft pending fresh exact-head CI and independent factual/technical review; no merge or deployment is requested.


## 19. Exact-head CI and main-vs-candidate runtime-role correction — 02/12/2026 07:07 UTC

### PR #125 exact-head CI

The exact HEAD `b4c3cf97ff1477cf870359013dcee9d9520bd05e` passed GitHub Actions run [#414](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46829815111): **7/7 jobs successful** (API, Web tests/lint/typecheck/build, Compose config, report-only dependency audit, Gitleaks, Docker image build, Compose smoke).

The exact audit log reports pip-audit `No known vulnerabilities found` and npm audit exit code `0` / `No known vulnerabilities were reported`. Compose smoke reports DB, Redis, API, Web and Worker healthy; published DB/Redis/API/Web ports on `127.0.0.1`; Alembic expected/actual revision `0001_pg_extensions`; connector simulation exit code `0`. Visible warnings remain: three ESLint peer-dependency ERESOLVE overrides (peer expectation ESLint 9.39.5) and deprecated Recharts 2.15.4.

### P1-A8 source DML inventory

Draft PR [#126](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/126) adds `docs/security/P1-A8_RUNTIME_DML_INVENTORY.md` on top of exact #122 candidate HEAD `a733c1d`. Commit `b9b04ed4dbecb6ae4ee55c52064d216119eb1555`, author/committer `BVDMANN`, one file / 78 lines, 1 ahead / 0 behind the parent. Its exact-head run [#413](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46829712440) completed **11/11 jobs successful**. It is a source inventory only; no local tests or DB grant changes are claimed.

### Critical main-vs-candidate correction

Direct inspection confirms runtime/migrator separation is **not integrated into main**. At main HEAD `d949c845704e5b56654eb6228d9729d02866715c`, `docker-compose.yml` builds API and Worker `DATABASE_URL` from `${POSTGRES_USER:-eii}`; the Postgres service also defaults `POSTGRES_USER` to `eii`. Main has no `db-bootstrap` or one-shot `migrate` service. Under the default configuration, API and Worker therefore connect using the bootstrap Postgres user. The separate `eii_runtime` / `eii_migrator` roles exist only on candidate PR #122 at `a733c1d`, not on main.

This is a Phase 0 / security release blocker. The loopback port bindings and Node 22 application image are present on main, but the runtime/migrator role separation is not. Do not treat #122 candidate evidence as proof of the current main configuration.

No Compose file, role, grant, default privilege, RLS policy, secret, application code, deployment or data was changed for this finding. Owner approval is still required before sensitive permission changes. PR #125's new documentation commits do not inherit run #414 validation; a fresh exact-head run is required.


## 20. Exact-head CI closure for documentation and P1-A8 inventory — 02/12/2026 07:53 UTC

### PR #125 — current documentation HEAD

PR [#125](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/125), branch `docs/status-reconcile-2026-12-02`, was at exact HEAD `a363dff2505832b4503526e7676a226b475469d4` (14 commits ahead / 0 behind `main` at `d949c845704e5b56654eb6228d9729d02866715c`) before this checkpoint. GitHub Actions run [#416](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46830187552) completed **7/7 jobs successfully** on that exact HEAD.

The retrieved job records and logs confirm API tests, Web tests/lint/typecheck/build, Compose configuration, report-only dependency audit, Gitleaks, four Docker image builds/non-root checks, and Compose smoke all succeeded. The audit log explicitly reports pip-audit `No known vulnerabilities found`; npm audit exit code `0` and `No known vulnerabilities were reported`. Compose smoke reports DB, Redis, API, Web and Worker healthy, the connector simulation exit code `0`, and published DB/Redis/API/Web host ports bound to `127.0.0.1`.

The Web install log still emits three npm ERESOLVE peer-dependency override warnings and the deprecation warning for Recharts 2.15.4. These remain visible and unresolved. The audit job remains report-only; a clean result on this exact tree is not a claim that future dependency changes are automatically clean.

### PR #126 — P1-A8 source inventory

Draft PR [#126](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/126), branch `security/p1-a8-runtime-dml-inventory`, targets the exact candidate tree from PR #122 (`a733c1d92e0b88d5d27923189fbb412e6d2114c7`) and changes only `docs/security/P1-A8_RUNTIME_DML_INVENTORY.md`. Its current HEAD `0141a474f48d1e92625d11eb53983a6fba525c23` passed exact-head run [#417](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46830214476): **11/11 jobs successful**, including API/PostgreSQL membership concurrency, first-admin PostgreSQL bootstrap, isolated RLS evaluation prototype, Linux agent tests, Web, Compose, Docker images, report-only dependency audit and Gitleaks.

The exact #417 audit log reports pip-audit `No known vulnerabilities found` and npm audit exit code `0` / no known vulnerabilities reported. Compose smoke confirms DB, Redis, API, Web and Worker healthy, connector simulation exit code `0`, and host ports on `127.0.0.1`. The same three ERESOLVE warnings and Recharts 2.15.4 deprecation warning remain visible in the Web install log.

PR #126 has no GitHub review submission recorded at this checkpoint. The existing #112 review text is signed “Ruby” but GitHub records the review author as `BVDMANN`; no separate Ruby login or Ruby-authored commit is established. The inventory remains a source-level review artifact, not an approved grant matrix or runtime SQL trace.

### Integration boundary and next acceptance

The current `main` baseline remains `d949c845704e5b56654eb6228d9729d02866715c`. Runtime/migrator separation exists in the candidate #122 tree, not in `main`; the main Compose default still connects API/Worker using the bootstrap Postgres user. Candidate #122's broad runtime grants and caller-settable GUC limitation also remain unresolved. No grant, role, default privilege, RLS policy, secret or permission was changed.

Next acceptance: independent review of #126's table/column/operation inventory, then a single coherent DB-bound tenant-context implementation with transaction lifecycle, HMAC verification, least-privilege grants and real-table negative tests. Owner approval is required before any sensitive grant/default-privilege change. No merge or deployment is requested.


## 20. ADR-0009 HMAC design, exact-head CI and demo boundary — 02/12/2026 09:26 UTC

### ADR-0009 / P1-A8 design hand-off

Draft PR [#128 — authenticated PostgreSQL tenant context](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/128) records the owner-selected HMAC-SHA-256 direction on the exact #122 application baseline `a733c1d92e0b88d5d27923189fbb412e6d2114c7`.

- Branch: `docs/p1-a8-authenticated-tenant-context-adr-0009`.
- Current HEAD: `109429fdfe8a527df8502869e10a681216ceb90a`; 5 commits ahead / 0 behind the exact #122 base.
- Files: new `docs/decisions/ADR-0009-authenticated-tenant-context.md` (253 lines) and one ADR index row.
- Commits: `70740c3`, `474148a`, `6d243f2`, `db2aac7`, `109429f`; GitHub author/committer for all five is `BVDMANN`.
- The ADR specifies versioned key IDs, distinct tenant/agent HMAC domains, a protected key store, narrowly scoped PostgreSQL `SECURITY DEFINER` verifier/setter functions, SQLAlchemy transaction binding, key rotation, revocation races and mandatory negative tests on real tables.
- It is design-only. No application code, migration, key, role, grant, default privilege, RLS policy, deployment or permission changed.

The older ADR-0009 belongs to the **test-only prototype chain #75–#95**: inactive identity/membership negatives (#75/#76), runtime privilege checks (#77), one-context-per-transaction/cardinality (#78/#83), HMAC advisory marker and savepoints (#84), key-rotation serialization (#85), READ ONLY SQLSTATE 25006 (#86), revocation row locks (#94), and REPEATABLE READ revocation SQLSTATE 40001 (#95). Exact-head runs #303/#304/#305/#306/#318/#324/#326/#327/#341/#342 all passed 10/10, but no formal independent PostgreSQL review is recorded. These fixtures do not integrate authenticated claims into the real API/SQLAlchemy lifecycle or production RLS/grants. The chain is strongly divergent from #122 (e.g. #84 132/73, #85 135/73, #86 137/73, #94 141/73, #95 143/73 ahead/behind). PR #128 supersedes the prototype ADR-0009 for the #122 line; reuse its scenarios as acceptance evidence but do not merge the chain wholesale or retain two ADR-0009 decisions.

Run [#422](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46850751977) completed **success, 11/11 jobs** on the previous #128 HEAD `db2aac729be12f806dd6befc0f6a3580233134da`. Logs confirm API 185 passed / 15 skipped; Web lint/typecheck/build; four non-root images (UIDs 999/1000/999/999); Compose role separation; Alembic downgrade to zero rows and re-upgrade through `0012_metric_source`; expected/actual head match; Linux collector heartbeat + 21 persisted agent metrics + audit; credential revocation HTTP 401; connector simulation exit code 0; and all published ports on loopback. pip-audit reports no known vulnerabilities; npm audit exits 0 with no known vulnerabilities. The three npm ERESOLVE peer-dependency overrides and Recharts 2.15.4 deprecation remain visible and unresolved. This validates the #122 candidate tree, not `main`.

The current #128 HEAD `109429f` is being checked by run [#426](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46851857114): 9/11 jobs succeeded; Docker image build and Compose smoke remain in progress. No final result is claimed for #426.

### Phase 0 / main baseline and historical PRs

Current `main` remains `d949c845704e5b56654eb6228d9729d02866715c`. Direct source inspection confirms:

- Web Dockerfile uses Node 22 in all three stages.
- Compose publishes DB, Redis, API and Web only on `127.0.0.1`.
- CI uses `checkout@v7.0.1`, `setup-node@v7.1.0`, `setup-python@v7.1.0`; dependency audit classification is explicit and does not use `continue-on-error` to hide tool failures.
- **Still a release/security blocker:** main Compose defaults PostgreSQL `POSTGRES_USER` to `eii`, and API/Worker `DATABASE_URL` use that same bootstrap account. Main has no `db-bootstrap` or one-shot `migrate` service. The `eii_runtime`/`eii_migrator` separation exists only on candidate #122, not on main.
- Main's GitHub branch metadata reports `protected=false` and no required status checks. No protection/permission change was made; this requires an owner decision.

PR #2 remains a historical branch with Node 20 and no loopback bindings; PR #3 has Node 22/loopback but retains old Actions v4/v5 and `continue-on-error` audits; PR #4 is a historical P1-A0 branch with the same old workflow generation. Their comparisons with main are #2: 6 ahead / 3 behind / 8 files; #3: 34 ahead / 3 behind / 14 files; #4: 48 ahead / 3 behind / 18 files. Their historical runs #37, #59 and #117 are successful on their old SHAs and do not validate current main. Do not merge any of them wholesale.

### Demo readiness — candidate versus integrated product

The exact #122 candidate tree contains real React Query API-backed pages for dashboard, organisations, users/roles, infrastructure assets, audit and infrastructure metrics, plus login/invitation routes. Its `apps/web/lib/api.ts` client calls the API; `demo-boundary-contract.test.mjs` asserts that the primary pages use authenticated API query functions, do not import `demo-data.ts`, and do not silently fall back to fixtures on API errors. Remaining fixtures have an explicit French simulated-data notice and reserved `.example.test` emails.

This is source/test evidence, not browser acceptance. At main HEAD the web tree contains only `apps/web/app/page.tsx` and `apps/web/lib/api.ts`; the organisations/users/infrastructure/audit/metrics routes are not integrated. No browser run or preview deployment is verified, and none was attempted.

### Repository inventory and attribution

REST pagination returned 125 open PRs (all authored under GitHub login `BVDMANN`), 128 branches, and one non-PR open issue (#1). No distinct Ruby GitHub login or Ruby-authored commit was established. The review/comment text labelled Ruby is recorded by GitHub under `BVDMANN`; it cannot be treated as an independently attributable account.

No merge, deployment, secret addition, branch deletion or permission change occurred.


## 21. Exact-head main-baseline CI closure — 02/12/2026 09:31 UTC

PR #125 current HEAD `4e852ca2822431d5c290d8a4aff9124a1c561dc0` passed exact-head run [#425](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46851491296): **7/7 jobs successful**.

- API, Web lint/typecheck/build, Compose config, report-only dependency audit, Gitleaks, Docker images and Compose smoke all succeeded.
- pip-audit: `No known vulnerabilities found`; npm audit exit code `0`, no known vulnerabilities reported.
- Web/Docker logs still show three npm ERESOLVE peer-dependency overrides and deprecated Recharts 2.15.4.
- Four images run non-root (API UID 999, Web UID 1000, Worker UID 999, Connector UID 999).
- Compose smoke on **main**: DB/Redis/API/Web/Worker healthy; connector-sim exit code 0; published DB/Redis/API/Web ports on `127.0.0.1`; Alembic downgrade leaves zero version rows and re-upgrade returns the single `0001_pg_extensions` head.
- This exact run validates the documentation PR's current main baseline. It does not validate the candidate #122 migration chain or runtime/migrator separation; main still lacks `db-bootstrap` and one-shot `migrate` services and defaults API/Worker to the `eii` bootstrap account.

No local test or browser acceptance is claimed. No code, migration, grant, role, policy, secret, permission, deployment, merge or destructive operation changed.


## P1-A8 — real application-table direct-GUC characterization (02/12/2026)

Draft [PR #135](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/pull/135) adds an executable characterization on top of the exact #131 base `6d142d855aaba924c3d88cbd8b9e24d13cec4f9e`.

- Branch: `test/p1-a8-direct-guc-forgery-characterization`.
- Exact HEAD: `c2091e2d341b8b8cd30f0e6ccb9d2627329237ab`.
- Exact-head GitHub Actions [run #438](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46941377941): **11/11 jobs successful**.
- The API PostgreSQL integration step executed `test_postgres_rls_application_tables.py` together with `test_postgres_rls_guc_forgery_characterization.py`: **4 passed in 0.46s**. The new test was executed, not skipped.
- The test uses the real `public.infrastructure_assets` table with RLS and FORCE RLS, under the non-superuser/non-`BYPASSRLS` runtime login. It establishes tenant A through the application helper, changes both transaction-local GUCs with direct SQL `set_config` to a second valid tenant B, and then reads B's asset in the same transaction.

**Interpretation:** this is a confirmed cross-tenant trust-boundary vulnerability, not a security pass. The test intentionally passes to reproduce the gap. P1-A8 remains blocked for production until a DB-side authenticated context boundary is integrated and the same direct-GUC attempt is proven to fail closed. The existing #84–#95 HMAC/advisory-lock work remains test-fixture prototype evidence, not application integration.

No production runtime code, migrations, database roles, grants, RLS policies, secrets, or deployments were changed by #135. Independent PostgreSQL/security review remains pending.
