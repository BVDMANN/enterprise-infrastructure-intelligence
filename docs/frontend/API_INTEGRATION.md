# Intégration frontend — API authentifiée EII

Cette page décrit l'état fonctionnel de la branche de démonstration intégrée. Une fonction est dite intégrée uniquement lorsque l'écran consomme une API réelle ; les états simulés et les limites opérationnelles restent explicitement signalés.

## Fonctions intégrées

- **Connexion et session locale** : `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout`. Le cookie de session opaque reste HttpOnly ; les mutations navigateur utilisent le jeton CSRF.
- **Organisations** : lecture des organisations accessibles, création, renommage et suppression logique via l'API tenant-scoped.
- **Membres, rôles et invitations** : lecture des memberships et rôles, gestion des memberships et invitations via les endpoints protégés. Les contrôles d'autorisation restent côté serveur ; l'interface ne constitue pas une frontière RBAC.
- **Inventaire Infrastructure** : `GET/POST /api/v1/organizations/{organization_id}/infrastructure/assets`, puis `PATCH/DELETE` sur un actif. La page lit et modifie des ressources réellement persistées par organisation.
- **Historique des métriques** : `GET /api/v1/organizations/{organization_id}/infrastructure/assets/{asset_id}/metrics`. La page `/infrastructure/metrics` est en lecture seule et distingue les sources `operator_api` et `agent_api`. Elle affiche des échantillons persistés, pas un flux temps réel. Un graphique SVG natif trace une tendance uniquement pour une série numérique homogène (un nom de métrique et une unité), avec un axe horizontal proportionnel au temps écoulé ; si tous les horodatages sont identiques, l’ordre des échantillons sert de repli. La série est triée par horodatage source et limitée aux 60 derniers échantillons ; les séries mixtes ou insuffisantes sont explicitement signalées.
- **Credentials d'agents** : création, liste de métadonnées et révocation par actif via `POST/GET/DELETE /api/v1/organizations/{organization_id}/infrastructure/assets/{asset_id}/agents[/{credential_id}]`. Le token brut n'est renvoyé qu'à la création ; le digest SHA-256 est conservé en base.
- **Collecteur Linux** : un collecteur hôte réel envoie `POST /api/v1/agent/heartbeat` puis `POST /api/v1/agent/metrics`. L'organisation et l'actif sont dérivés du credential ; le client n'envoie pas d'identifiant tenant.
- **Dashboard** : l'état de l'API, le nombre d'organisations accessibles, les utilisateurs uniques issus des memberships, l'inventaire enregistré et les derniers événements d'audit proviennent des API authentifiées.
- **Audit** : la page Audit et le panneau du dashboard lisent les événements persistés. La couverture des opérations métier reste partielle ; l'absence d'un événement ne prouve pas qu'aucune action n'a eu lieu.

### Preuve d'intégration agent

Le run GitHub Actions [CI #335](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46298338582), sur le HEAD `f1ecd8b1e2ca6854a3de09c7fc339b2910390c96`, a terminé avec **10/10 jobs réussis**. Le smoke Compose a exécuté un cycle du collecteur Linux réel contre l'API et PostgreSQL de la stack éphémère : **23 métriques persistées**, heartbeat, événement d'audit avec nombre d'échantillons cohérent, digest SHA-256 vérifié, token absent des logs/audit, puis révocation et refus HTTP 401 au cycle suivant. Cette preuve concerne la stack CI jetable ; elle ne prouve pas une installation sur un hôte client.

## Sécurité de session, tenant et PostgreSQL

- Les requêtes navigateur utilisent `credentials: include` et `cache: no-store`. Le navigateur ne lit jamais le cookie opaque `eii_session`. Les mutations envoient `X-CSRF-Token`.
- Les contrôles de session, membership et RBAC du serveur restent autoritaires. Un identifiant d'organisation fourni par le navigateur n'accorde aucun accès à lui seul.
- Les migrations `0009_application_table_rls` et `0010_infrastructure_metrics` activent les policies RLS sur les tables applicatives et métriques ; `0011_infrastructure_agent_credentials` et `0012_metric_ingestion_source` ajoutent le cycle de vie des credentials et la provenance d'ingestion. La CI teste les accès tenant sous le rôle PostgreSQL runtime non-superutilisateur.
- **Limite de sécurité à conserver** : le contexte tenant des requêtes métier est encore établi à partir de GUC transactionnels définis par le runtime applicatif. Les policies RLS et les tests protègent les chemins applicatifs normaux, mais ce mécanisme ne constitue pas à lui seul une frontière contre une injection SQL arbitraire ou un runtime compromis.
- Le prototype de contexte tenant validé séparément dans les PR P1-A8 n'est pas intégré au gestionnaire de transactions de l'application. Il ne doit pas être présenté comme une garantie de production avant revue PostgreSQL/SQLAlchemy indépendante et tests d'intégration sur le chemin applicatif réel.
- La configuration CORS doit autoriser exactement l'origine du frontend. En développement, le défaut est `http://localhost:3000`. `NEXT_PUBLIC_API_URL` est une variable publique et ne doit contenir aucun secret. Un compte réel est créé par la procédure d'amorçage administrateur documentée dans `apps/api/scripts/bootstrap_admin.py`.

## Démo, fonctions non livrées et limites opérationnelles

- **Authentification** : la connexion locale par session serveur est intégrée. OIDC fédéré et MFA ne sont pas livrés.
- **Inventaire ≠ découverte** : les actifs sont enregistrés dans PostgreSQL ; aucune découverte automatique Proxmox, VM, conteneur, cluster, AWS ou Azure n'est livrée.
- **Supervision ≠ alerting** : les métriques reçues sont persistées et consultables ; pas de streaming temps réel, polling de métriques, moteur d'alertes, incidents ou corrélation d'événements.
- **Agent Linux** : le collecteur mesure l'hôte Linux où il tourne (CPU, mémoire, filesystem racine et compteurs réseau par interface). Pas d'intégration API Proxmox ni de découverte des invités.
- **Fiabilité de l'agent** : pas de spool hors ligne, de clé d'idempotence batch ni de retry automatique ; une perte de réponse après commit peut entraîner des doublons au cycle suivant. Pas de mTLS ni de rotation automatique des credentials.
- **systemd** : CI exécute `systemd-analyze verify` sur l'unité ; elle n'installe ni ne démarre le service sur un hôte cible et ne valide pas toutes les distributions Linux.
- **Audit** : seuls les événements effectivement instrumentés sont affichés ; la couverture métier est incomplète.
- Le dépôt conserve un fichier de fixtures `apps/web/lib/demo-data.ts` contenant des valeurs fictives explicitement signalées. Ces valeurs ne sont pas une source de vérité client et ne doivent jamais remplacer silencieusement une erreur API. Les pages principales dashboard, organisations, utilisateurs, inventaire, audit et métriques de cette branche utilisent les API authentifiées pour les données qu'elles annoncent comme réelles.

Aucune de ces validations ne constitue une revue de sécurité indépendante, une homologation production ou un déploiement.