# Démonstration locale EII — runbook

> Ce runbook cible la branche de démonstration issue de PR #91, actuellement
> non fusionnée. Il ne décrit pas l'état de la branche main, qui reste sur
> les fondations Phase 0. Vérifier la branche avant de suivre ces étapes.

## Périmètre démontrable

Sur cette branche, les parcours suivants utilisent des API et des données
persistées : connexion/session locale, organisations, memberships/rôles,
invitations, inventaire d'actifs, historique des métriques, credentials
d'agents, collecteur Linux, dashboard et événements d'audit.

Les limites restent explicites : le connecteur Compose est simulé ; le
collecteur Linux mesure l'hôte où il tourne ; il n'y a pas de découverte
Proxmox/VM, de streaming temps réel, d'alerting, d'OIDC/MFA, de mTLS, de
spool hors ligne ou de retry/idempotence.

## Prérequis

- Docker Engine et Docker Compose v2 fonctionnels.
- Bash sur Linux ou macOS.
- Python 3.12 pour l'initialisation du premier administrateur.
- Une copie locale de la branche de démonstration.

Ne pas exposer les ports de développement sur un réseau public. Dans cette
branche, les ports PostgreSQL, Redis, API et Web sont publiés sur
127.0.0.1 uniquement.

## 1. Démarrer la stack

Depuis la racine du dépôt :

~~~bash
git switch integration/p1-demo-api-docs
cp .env.example .env
# Garder les valeurs change_me_* uniquement pour un poste local isolé.
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
~~~

Attendre que PostgreSQL, l'API, le Web et le Worker soient healthy et que les
services one-shot db-bootstrap et migrate aient terminé avec le code 0.

En cas de doute, inspecter les logs :

~~~bash
docker compose logs --tail=100 db db-bootstrap migrate api web worker
~~~

Adresses locales :

- Web : http://localhost:3000
- API health : http://localhost:8000/health
- Documentation API : http://localhost:8000/docs

## 2. Créer le premier administrateur

Aucun compte ni mot de passe de démonstration n'est précréé. Le script de
bootstrap doit utiliser le compte PostgreSQL migrator, distinct du compte
runtime de l'API. Il refuse maintenant d'utiliser DATABASE_URL seul.

Depuis la racine du dépôt :

~~~bash
cd apps/api
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt

# Charger les variables de développement du fichier .env racine.
set -a
. ../../.env
set +a

# Le bootstrap utilise le rôle migrator, pas eii_runtime.
export MIGRATION_DATABASE_URL="postgresql+psycopg://${POSTGRES_MIGRATOR_USER}:${POSTGRES_MIGRATOR_PASSWORD}@127.0.0.1:5432/${POSTGRES_DB}"
python -m scripts.bootstrap_admin
~~~

Le script demande interactivement l'adresse e-mail, le nom, l'organisation,
le slug et un mot de passe confirmé sans l'afficher. Il refuse de créer un
deuxième administrateur si un utilisateur existe déjà.

Si le mot de passe migrator contient des caractères réservés aux URL, encoder
le nom d'utilisateur et le mot de passe avant de construire
MIGRATION_DATABASE_URL. Ne jamais placer un vrai secret dans Git, dans un
argument de commande ou dans un journal.

Après le bootstrap, ouvrir http://localhost:3000/login et utiliser uniquement
les identifiants saisis pendant cette opération.

## 3. Parcours de démonstration

1. **Dashboard** : vérifier l'état de l'API, les organisations accessibles,
   les utilisateurs uniques, l'inventaire et les derniers événements d'audit.
2. **Organisations** : créer ou renommer une organisation ; vérifier que
   l'accès dépend du membership et du rôle serveur.
3. **Utilisateurs & rôles** : consulter les membres et gérer les memberships
   selon les permissions du compte.
4. **Infrastructure** : créer un actif ; il s'agit d'un inventaire enregistré,
   pas d'une découverte automatique.
5. **Métriques** : consulter l'historique persistant et distinguer
   operator_api de agent_api. Ce n'est pas un flux temps réel.
6. **Agents** : créer un credential pour un actif. Le token brut n'est
   retourné qu'une fois ; le conserver dans un fichier local protégé.
7. **Audit** : vérifier les événements réellement instrumentés. La couverture
   du journal reste partielle.

Le service connector-sim produit explicitement des données simulées. Ne pas
les présenter comme une infrastructure client réelle.

## 4. Collecteur Linux réel (facultatif)

Le collecteur mesure la machine Linux sur laquelle il s'exécute. Il ne
découvre ni hyperviseur Proxmox ni machines virtuelles.

Après création du credential dans l'interface, créer localement un fichier
d'environnement protégé, par exemple /etc/eii-agent/agent.env, contenant
l'URL locale de l'API et le token. Restreindre les permissions à root
(mode 0600) et ne pas commiter ce fichier.

Pour un test local uniquement, l'URL peut être
http://127.0.0.1:8000 ; le collecteur n'accepte HTTP qu'en loopback explicite.
Suivre ensuite la procédure « Manual smoke run » de agents/linux/README.md.
Ne pas mettre le token dans la ligne de commande ou dans l'historique shell.

Après un cycle, vérifier dans l'interface l'horodatage heartbeat, les métriques
agent_api et l'événement d'audit associé. La CI prouve le chemin E2E dans une
stack jetable ; elle ne prouve pas l'installation systemd sur un hôte client.

## 5. Arrêter sans supprimer les données

Depuis la racine du dépôt :

~~~bash
docker compose down
~~~

Cette commande arrête et retire les conteneurs/réseaux de la stack mais
conserve le volume PostgreSQL. Ne pas ajouter -v si l'objectif est de
préserver les données locales.

## Limites de sécurité et de production

Cette démonstration n'est pas homologuée pour la production. Le prototype
P1-A8 de contexte tenant PostgreSQL n'est pas intégré aux transactions
SQLAlchemy de l'application. Les GUC tenant du runtime restent une limite
documentée face à une injection SQL arbitraire ou à un runtime compromis.
OIDC/MFA, mTLS, découverte Proxmox/VM, alertes, reprise hors ligne et
idempotence ne sont pas livrés.
