# ADR-0009 — DB-validated transaction-scoped tenant context

- **Status:** Proposé — prototype CI isolé uniquement ; aucune adoption applicative ou production.
- **Date:** 2026-11-28.
- **Related:** ADR-0005, ADR-0007, PR #47, #49, #64, #68, #71, #72.

## Context

Les politiques RLS applicatives existantes s'appuient sur les paramètres PostgreSQL
`app.current_organization_id` et `app.current_user_id`. Un rôle runtime peut
appeler `set_config(..., true)` avec des valeurs arbitraires. Les politiques
actuelles protègent donc contre les filtres tenant oubliés lorsque le contexte
applicatif est correct, mais elles ne constituent pas une frontière contre une
injection SQL arbitraire exécutée avec le rôle runtime.

Le prototype ADR-0007 démontre les mécaniques RLS, mais utilise lui aussi un GUC
caller-settable. La séparation runtime/migrator et les tests RLS sur les vraies
tables sont nécessaires, mais ne rendent pas le GUC authentique.

## Hypothèse évaluée

Un contexte transactionnel peut être lié à une session serveur déjà valide, sans
faire confiance aux identifiants d'organisation/utilisateur fournis seuls par le
client SQL :

1. Une fonction PostgreSQL étroitement accordée, `SECURITY DEFINER`, reçoit le
   token de session opaque déjà présenté par l'utilisateur.
2. Elle calcule son digest et vérifie la session, son expiration/révocation,
   l'utilisateur actif/non supprimé, le membership actif et l'organisation non
   supprimée.
3. Elle lit une clé HMAC privée, inaccessible au rôle runtime, et calcule une
   empreinte de contexte à partir de l'organisation, de l'utilisateur, du PID
   PostgreSQL et de l'identifiant de transaction.
4. Elle acquiert un advisory lock transactionnel avec cette empreinte puis pose
   les deux GUC en `SET LOCAL`.
5. Les helpers appelés par les politiques RLS recalculent l'empreinte et
   vérifient que le lock correspondant est détenu par le backend courant.
   Modifier directement les GUC ne crée pas ce lock et doit donc rester
   fail-closed.

La clé du prototype est générée dans la base éphémère par pgcrypto ; aucune clé,
aucun token réel et aucun secret CI n'est ajouté au dépôt. Le lock transactionnel
est libéré automatiquement au commit ou au rollback. Le PID et l'identifiant de
transaction empêchent de réutiliser un lock d'une autre connexion ou transaction.

## Preuve CI isolée

Le test ajouté à `apps/api/tests/test_postgres_rls_evaluation.py` crée un schéma
et deux rôles temporaires non-superutilisateurs dans la base PostgreSQL jetable.
Il vérifie :

- absence de contexte : lecture vide ;
- falsification directe des deux GUC : lecture vide ;
- session valide : lecture limitée à son organisation ;
- changement des GUC après validation : aucun accès à l'autre organisation ;
- INSERT cross-tenant refusé avec SQLSTATE `42501` ;
- sessions expirée ou révoquée : contexte refusé avec SQLSTATE `28000` ;
- lecture directe des tables de sessions et de clé privée interdite au runtime ;
- réutilisation de connexion après commit : aucun contexte hérité ;
- autre backend : impossible de réutiliser le lock de la première connexion ;
- session valide de l'autre organisation : accès limité à cette autre organisation.

Les fonctions utilisent un `search_path` fixé à `pg_catalog`, des références
qualifiées et des droits EXECUTE ciblés. La fonction de vérification interne
n'est pas exécutable par PUBLIC/runtime.

## Contrat mono-contexte — prototype CI isolé

Le lot de validation P1-A8 ajoute au **fixture PostgreSQL isolé** un contrat
mono-contexte par transaction. Il ne modifie pas les migrations applicatives,
les policies RLS métier ni le helper SQLAlchemy utilisé par l'API.

Le fixture utilise deux advisory locks distincts :

1. Un marqueur transactionnel bigint dérivé par HMAC avec le secret privé du
   fixture et le couple PID backend / identifiant de transaction. Il utilise
   la variante bigint (objsubid = 1) ; son domaine est séparé de celui du lock
   d'identité.
2. Le lock d'identité HMAC existant, calculé à partir de l'organisation, de
   l'utilisateur, du PID et de l'identifiant de transaction. Il utilise la
   variante à deux entiers (objsubid = 2) et reste la preuve d'autorisation
   vérifiée par trusted_context_valid.

Au premier appel valide, le fixture lit le secret privé, calcule le marqueur
HMAC, puis tente de l'acquérir avec pg_try_advisory_xact_lock avant le lock
d'identité et l'écriture des deux GUC transactionnels. Le rôle runtime ne peut
pas lire la table du secret et ne peut donc pas prédire le marqueur à partir du
PID seul. Si un backend détient déjà exactement le marqueur courant,
l'établissement échoue immédiatement avec SQLSTATE 55P03, sans attendre.
Le test dérive la clé dans le harness sous le rôle owner pour simuler cette
contention avec un second backend runtime.

Le marqueur inclut l'identifiant de transaction : une clé observée dans
pg_locks pendant une transaction devient obsolète au commit/rollback. Le
test conserve volontairement cette ancienne clé dans un autre backend pendant
la transaction suivante et vérifie que le même backend peut alors établir le
contexte B. Cela évite qu'une clé révélée pendant une transaction puisse
empoisonner les transactions ultérieures d'une connexion poolée.

Lors d'un appel suivant dans la même transaction :

- le même token est idempotent uniquement si les deux GUC correspondent encore
  à l'identité résolue et si trusted_context_valid confirme le lock initial ;
- un token valide pour une autre identité est refusé avec SQLSTATE 25000 ;
- des GUC effacés, modifiés ou falsifiés ne permettent pas de remplacer le
  premier contexte, même si le caller présente ensuite un autre token valide ;
- le marqueur transactionnel est libéré automatiquement au commit ou rollback.

Le fixture couvre maintenant les séquences A→B (B refusé), A→B→A (A reste le
seul contexte valide), la répétition idempotente de A, la tentative de passer
à B après falsification manuelle des GUC, un rollback suivi d'une nouvelle
transaction autorisant B, la contention non bloquante et la rotation de la clé
sérialisée avec une transaction active.

**Limite inchangée :** cette preuve porte uniquement sur des tables, rôles,
tokens et fonctions temporaires créés par le job CI. Elle ne démontre pas
l'intégration du mécanisme à l'authentification réelle, aux transactions
SQLAlchemy ou aux policies RLS métier en production. Aucun changement de
production n'est revendiqué.

## Rotation concurrente de la clé privée

La lecture de la ligne singleton `context_keys` dans
`set_tenant_context` utilise `SELECT ... FOR SHARE`. Le verrou de ligne est
conservé jusqu'au commit/rollback de la transaction qui a établi le contexte.
Une rotation effectuée par `UPDATE context_keys SET secret = ...` entre donc
en conflit avec les transactions actives qui utilisent cette clé et ne peut
pas remplacer le secret au milieu d'une transaction.

Le test à deux connexions vérifie le contrat suivant :

- T établit A et écrit une ligne A ;
- une connexion privilégiée tente de remplacer la clé avec un
  `lock_timeout` de 100 ms : l'UPDATE est refusé avec SQLSTATE `55P03`
  pendant que T reste ouverte ;
- T ne peut pas remplacer A par B et conserve le contexte A ;
- après le commit de T, la rotation réussit ;
- une nouvelle transaction établit B avec la nouvelle clé et écrit B ;
- les vérifications après commit retrouvent séparément la ligne A et la ligne B.

La procédure de rotation doit mettre à jour la même ligne singleton dans une
transaction ; elle doit prévoir un délai borné, la surveillance des transactions
longues et une procédure de reprise si le verrou ne peut pas être obtenu.
Une transaction de contexte longue retarde volontairement la rotation. Le
verrouillage de ligne suppose également une transaction PostgreSQL non
read-only ; le comportement en transaction strictement read-only doit être
validé séparément avant toute intégration applicative. Cette preuve reste
limitée au fixture CI et ne remplace pas une revue indépendante du cycle de vie
des clés, du pool SQLAlchemy et des privilèges de rotation.


Le contrat read-only est maintenant testé explicitement : dans une transaction
PostgreSQL `READ ONLY`, l'appel à `set_tenant_context` échoue lorsque son
`SELECT ... FOR SHARE` tente de verrouiller `context_keys`, avec SQLSTATE
`25006`. Le test récupère la transaction via un savepoint, confirme que
`current_organization_id()` reste NULL et que le rôle runtime ne voit aucune
ligne tenant. Le prototype ne prend donc pas en charge l'établissement d'un
contexte dans une transaction strictement read-only. Toute intégration doit
choisir explicitement une transaction read-write pour l'établissement du
contexte ou concevoir une stratégie alternative offrant une garantie de
sérialisation équivalente ; supprimer le verrou sans preuve de remplacement
n'est pas acceptable.

## Savepoints et sous-transactions — sémantique vérifiée

PostgreSQL libère les verrous acquis après un savepoint lorsque l'on revient à ce
savepoint avec `ROLLBACK TO SAVEPOINT`. Les verrous acquis dans un bloc PL/pgSQL
qui échoue sont également libérés. Les changements `SET LOCAL` effectués après le
savepoint sont annulés avec ce sous-ensemble de la transaction. Voir la
documentation PostgreSQL sur les verrous explicites et advisory locks :
https://www.postgresql.org/docs/16/explicit-locking.html

Le test du fixture couvre maintenant les deux issues :

- **Savepoint libéré normalement (`RELEASE`) :** le marqueur, le lock d'identité
  et les GUC établis dans le savepoint restent actifs dans la transaction
  englobante ; un token B est refusé avec SQLSTATE `25000` et le contexte A
  reste valide.
- **Savepoint annulé (`ROLLBACK TO`) après établissement de A :** le marqueur,
  le lock d'identité, les GUC `SET LOCAL` et les écritures effectuées dans ce
  savepoint sont tous annulés. La même transaction englobante peut alors
  établir B ; une vérification après commit confirme que l'écriture A annulée
  est absente et que l'écriture B seule subsiste.

Cette seconde séquence ne préserve aucun effet métier de A : elle suit la
sémantique d'annulation PostgreSQL. Elle signifie toutefois que le prototype ne
fournit pas une épingle d'identité irréversible pour toute la durée de la
transaction englobante si le premier contexte est lui-même entièrement annulé
dans un savepoint. Le contrat démontré est donc celui d'un contexte unique dans
la portée transactionnelle qui survit, pas une interdiction absolue de changer
d'identité après le rollback complet de cette portée. Si le produit exige cette
invariant plus stricte au niveau de la transaction englobante, un mécanisme
supplémentaire intégré au cycle de vie transactionnel SQLAlchemy devra être
conçu et revu indépendamment. Ne pas remplacer simplement le lock transactionnel
par un lock de session sans définir son déverrouillage et le reset du pool.

## Révocation pendant une transaction

Le premier SELECT de `set_tenant_context` verrouille avec `FOR SHARE` les
lignes `session_row`, `organization_row`, `user_row` et `membership_row`
pendant toute la transaction qui établit le contexte. La validation initiale
est ainsi sérialisée avec les mutations de révocation, désactivation et
suppression logique sur ces lignes :

- Si le contexte acquiert les verrous en premier, les mutations concurrentes
  attendent la fin de la transaction ; le fixture vérifie un refus par
  `lock_timeout` (SQLSTATE `55P03`) puis leur réussite après commit.
- Si la révocation détient déjà le verrou de session, l'établissement du
  contexte attend ou échoue selon `lock_timeout`. Après le commit de la
  révocation, une nouvelle tentative échoue avec SQLSTATE `28000`.
- Le fixture vérifie également qu'après le refus aucun GUC tenant n'est posé
  et aucune ligne tenant n'est visible.

Le helper `trusted_context_valid` vérifie ensuite le lock HMAC associé au
contexte ; il ne relit pas la session à chaque évaluation RLS. Le contrat est
donc **transaction-bound** : une révocation ne coupe pas une transaction déjà
autorisée, mais les nouvelles transactions voient la mutation une fois celle-ci
commise. Les transactions longues peuvent retarder la révocation. Avant toute
adoption applicative, il faut fixer des limites de durée et de `lock_timeout`,
vérifier l'ordre des verrous pris par les mutations multi-tables et tester les
deadlocks ainsi que le comportement sous les niveaux d'isolation autres que
READ COMMITTED. Cette preuve reste limitée au fixture CI.

## Isolation REPEATABLE READ — snapshot antérieur à la révocation

Le fixture teste également une transaction `REPEATABLE READ` qui établit son
snapshot avant qu'une autre connexion ne révoque une session. Lorsque la
première transaction tente ensuite `set_tenant_context`, le `SELECT ... FOR
SHARE` rencontre une version de ligne modifiée après son snapshot et PostgreSQL
renvoie SQLSTATE `40001` (serialization_failure). Le test vérifie que le
savepoint récupère l'erreur sans établir de GUC tenant et que le rôle runtime
ne voit toujours aucune ligne tenant. Une transaction `READ COMMITTED` fraîche
voit ensuite la révocation et refuse le même token avec SQLSTATE `28000`.

L'appelant doit abandonner la transaction `REPEATABLE READ` en échec et
recommencer dans une nouvelle transaction si une reprise est appropriée ; il
ne doit pas retenter l'établissement du contexte dans le même snapshot. Ce
comportement est une preuve du fixture PostgreSQL isolé, pas une politique de
retry implémentée dans l'API ou dans SQLAlchemy de production.

## Limites et risques à lever avant adoption

Ce résultat reste une preuve de concept, pas une solution production approuvée.

- Il faut adapter la fonction au vrai modèle de sessions et au vrai cycle
  d'authentification ; le test emploie des tables isolées.
- L'API doit transmettre le token de session sans le journaliser, le placer dans
  un GUC ou l'exposer à des requêtes non liées. Un token valide demeure un
  bearer credential pour son identité/organisation.
- Une compromission complète du processus API ou le vol d'un token d'une autre
  organisation n'est pas résolu par ce mécanisme.
- La disponibilité de pgcrypto, la génération/rotation de la clé privée, les
  privilèges des fonctions, la gestion des connexions poolées et les opérations
  des workers/agents doivent être examinés.
- Le contrôle via `pg_locks` peut ajouter un coût par évaluation RLS ; il faut
  mesurer les plans et le débit sous charge.
- Les advisory locks sont une ressource partagée : le comportement en cas de
  saturation, de collision ou de tentative de déni de service doit être testé.
- Le contexte des agents, tâches planifiées, support multi-organisation,
  migrations et opérations plateforme nécessite un contrat distinct.
- Aucune politique RLS métier existante n'est remplacée dans ce lot.

## Critères avant toute adoption

1. Revue indépendante sécurité PostgreSQL/SQLAlchemy du diff et du modèle de
   menace.
2. Intégration explicite à l'authentification réelle et au gestionnaire de
   transactions, avec token absent des logs et GUC.
3. Tests négatifs contre toutes les tables RLS réelles, toutes les mutations,
   les révocations, les changements de membership, le rollback et le pool.
4. Tests de concurrence, de performance et de résistance au déni de service.
5. Procédure de rotation et de restauration de la clé documentée et testée.
6. Revue séparée des contextes agents/workers avant d'élargir l'accès.
7. Contrat mono-contexte ou multi-contexte explicitement décidé et testé, y
   compris les séquences A→B et A→B→A et la sémantique de révocation en
   transaction longue.

**Décision actuelle :** conserver les politiques actuelles fail-closed et leur
limite documentée. Ne pas présenter ce prototype comme une isolation complète,
ne pas activer de nouvelle table et ne pas déployer ce mécanisme avant revue et
intégration explicites.
