# Predylics — Dossier de conception architecturale

- **Système :** Predylics — Plateforme WhatsApp agentique (`predylics-backend` v0.1.0)
- **Dépôt :** `https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform` (`main`, HEAD de référence `487d926ce3f6a387dcec35ec8c819068404d7b62`)
- **Référentiels d'audit :** `System Design Compliance Protocol.md` + `Five-Layer Architecture Compliance Audit & Refactoring.md`

## 1. Contexte système et acteurs

Predylics est un **monolithe modulaire** hébergé dans un dépôt unique, bâti sur Python 3.12, FastAPI, PostgreSQL 17, SQLAlchemy 2 (asyncpg) et Alembic (`0001`–`0005`), desservant deux workflows métier WhatsApp strictement isolés au-dessus d'une colonne vertébrale transactionnelle inbox/outbox partagée :

| Acteur | Canal d'interaction | Niveau de confiance | Actions autorisées |
| --- | --- | --- | --- |
| **Chef de chantier PIOLET** | Meta WhatsApp Cloud API (texte et audio) | Entrée externe non fiable | Demander des devis de matériaux (`STD`, `HYD`, `MINI`), modifier/annuler des devis ouverts, confirmer explicitement le devis actif (`Je valide le devis <N>`). |
| **Patient médical** | Meta WhatsApp Cloud API (bilan biologique PDF) | Entrée externe non fiable ; identité résolue strictement via l'identifiant d'expéditeur WhatsApp vérifié (`from`) | Soumettre des résultats de laboratoire au format PDF ; recevoir uniquement l'ordonnance PDF autorisée par le médecin pour l'identité enregistrée correspondante. |
| **Médecin authentifié** | Console web FastAPI intégrée `/doctor` + `/api/medical/*` | Authentifié par jeton Bearer haché SHA-256 ou cookie `HttpOnly` chiffré + CSRF | Enregistrer/révoquer des patients, effectuer la rotation des numéros WhatsApp E.164, téléverser/remplacer/autoriser/révoquer des ordonnances, mettre à jour le contact du médecin et le Meta Phone Number ID, réconcilier les transmissions `UNKNOWN`, consulter le journal de traçabilité. |
| **Administrateur d'amorçage plateforme** | `X-Bootstrap-Token` (`POST /api/medical/doctors`) ou CLI `predylics.prescriptions.manage` | Opérateur à haut privilège | Amorcer les comptes médecins initiaux. |
| **Meta WhatsApp Cloud API** | Webhooks HTTPS (`HMAC-SHA256`) & Graph API v22.0 | Fournisseur externe | Acheminer les messages entrants et accusés de statut ; accepter les envois sortants de textes et de PDF. |
| **Fournisseurs IA / Parole optionnels** | NVIDIA API Catalog, TokenRouter (HTTP JSON) ; `faster-whisper` + FFmpeg en local | Sortie de modèle externe non fiable (voie PIOLET UNIQUEMENT) | Extraction de secours optionnelle du code produit (SKU) à partir de fragments de commande en français nettoyés sans PII ; transcription vocale française hors ligne. Jamais connecté au workflow médical. |

## 2. Capacités métier et frontières de confiance

1. **Commerce déterministe PIOLET (Assistant de commande) :** Commande WhatsApp sur un fil unique avec calcul exact en `Decimal` arrondi à l'entier supérieur (`ceil(area / coverage)`), tarification en centimes entiers, devis immuables versionnés, invalidation automatique des devis ouverts antérieurs, frontière explicite de validation du devis et réservation du stock atomique verrouillée par ligne (`FOR UPDATE`) dans PostgreSQL.
2. **Coffre-fort documentaire médical zéro-IA (Workflow médical) :** Réception PDF strictement déterministe, résolution de l'expéditeur WhatsApp vérifié vers le patient avant tout téléchargement de média, validation `%PDF` / `%%EOF` / contenu actif / SHA-256, stockage privé à clé opaque (système de fichiers local ou `GoogleCloudStorageClient`), autorisation du patient gérée par le médecin via `/doctor`, revalidation en 7 points avant transmission du document sous verrou, prévention des doublons et réconciliation sûre des états `UNKNOWN`.
3. **Frontières de confiance :**
   - **Frontière A (Internet public → Entrée FastAPI) :** Vérification de signature HMAC-SHA256 + plafond de corps en streaming à `1 MiB` sur `/webhooks/whatsapp` ; cookies Fernet `HttpOnly; SameSite=Strict` + `X-CSRF-Token` + vérification same-origin sur `/api/medical/*` ; aucune route PDF publique.
   - **Frontière B (Voie IA PIOLET ↔ Voie médicale zéro-IA) :** Imposée statiquement via des tests AST d'imports transitifs (`tests/test_architecture.py`) et dynamiquement via `worker.build_handlers()`.
   - **Frontière C (Worker → Fournisseurs externes) :** Délais d'expiration explicites, listes blanches d'hôtes anti-SSRF (`graph.facebook.com`, `lookaside.fbsbx.com`, points de terminaison fixes NVIDIA/TokenRouter), séparation des erreurs `NotSent` vs `UNKNOWN` et disjoncteur logiciel (`CircuitBreaker`) à échec rapide sur les appels LLM sortants.

## 3. Hypothèses de charge (explicitement séparées des faits observés)

- **QPS en production, nombre de locataires actifs, volume de rétention des données, objectif SLA/disponibilité et ratio lecture/écriture :** **`UNKNOWN`** (aucune télémétrie de trafic de production n'existe ; le sujet technique ne spécifie aucun débit cible).
- **Hypothèses provisoires de conception (déploiement pilote de petite à moyenne taille) :**
  - Volume lecture/écriture faible à modéré (`< 20 req/s` en webhooks, `< 50` médecins concurrents, `< 100k` lignes/an par table).
  - La cohérence forte et l'auditabilité priment sur un très haut débit d'écriture horizontal.
  - API Cloud Run configurée à `min=0..max=10`, concurrence `40`, `512 MiB` RAM (`infra/main.tf`).

## 4. Justification des choix technologiques

| Composant | Technologie retenue | Justification |
| --- | --- | --- |
| **Runtime & API** | Python 3.12 + FastAPI + Uvicorn | E/S asynchrones pour l'ingestion des webhooks et les appels Graph API ; validation native Pydantic v2 ; aucun runtime Node.js séparé requis pour `/doctor`. |
| **Base de données principale** | PostgreSQL 17 + SQLAlchemy 2 + Alembic | Clés étrangères relationnelles strictes, clés étrangères composites verrouillant `(patient_id, report_id, authorization_id, prescription_id)`, index uniques partiels, `FOR UPDATE SKIP LOCKED`, verrous consultatifs (`advisory locks`) et déclencheurs PL/pgSQL d'immuabilité. |
| **File / Outbox** | Inbox/Outbox transactionnel PostgreSQL | Validation atomique des mutations d'état + intention d'envoi sortant + événement du journal de traçabilité en une seule transaction ACID, sans risque de double écriture ni coût d'exploitation d'un courtier supplémentaire à l'échelle pilote. |
| **Coffre-fort PDF privé** | `LocalPrivateStorage` / `GoogleCloudStorageClient` | Clés UUID opaques, écritures locales en création exclusive `0o600`, `if_generation_match=0` sur GCS, `uniform_bucket_level_access`, `public_access_prevention = "enforced"`, vérification SHA-256 à chaque lecture. |
| **IA & Parole (PIOLET uniquement)** | NVIDIA / TokenRouter (`OrderProvider`) + `faster-whisper` local + FFmpeg | Extraction JSON interchangeable en une seule tentative avec post-validation déterministe ; la transcription vocale française locale en int8 garde l'audio vocal hors des API STT tierces. |

## 5. Synthèse d'applicabilité des 20 concepts (classification pré-audit)

| # | Concept | Classification | Justification concise |
| :-: | --- | --- | --- |
| 1 | DNS | **APPLIES** | Noms d'hôtes pilotés par variables d'environnement (`POSTGRES_HOST`, `WHATSAPP_API_BASE_URL`, FQDN HTTPS fixes des fournisseurs) ; zéro IP non-loopback codée en dur. Le TTL DNS à l'exécution et le basculement du pool DB restent `UNVERIFIED` jusqu'au test en préproduction. |
| 2 | Équilibrage de charge | **APPLIES** | API sans état derrière l'équilibreur de charge Cloud Run ; `/health` + `/ready`, `SIGTERM` 15s, sessions par cookie Fernet. L'arrêt d'une instance en plein trafic reste `UNVERIFIED` jusqu'au test d'équilibrage en préproduction. |
| 3 | CDN | **N/A** | La console `/doctor` authentifiée à faible trafic sert 3 minuscules ressources statiques (`no-store`) et aucun média médical public ; un CDN ajouterait du risque sans bénéfice. |
| 4 | Mise en cache | **DEFERRED** | Les lectures indexées directes sur PostgreSQL suffisent à l'échelle pilote ; un cache partagé ferait courir le risque de lire une autorisation du patient ou un stock périmés. À réévaluer si le QPS de lecture > 200 ou p95 lecture DB > 50 ms. |
| 5 | Limitation de débit | **DEFERRED** | Cloud Run multi-instances impose une limitation périmétrique partagée (Cloud Armor / Redis) ; des compteurs locaux en mémoire cassent la montée en charge horizontale. À réévaluer avant d'activer `allow_unauthenticated_webhook = true` en production. |
| 6 | Montée en charge horizontale | **APPLIES** | API sans état avec le backend GCS ; le worker utilise `FOR UPDATE SKIP LOCKED` + jetons de cloisonnement (*fencing tokens*). Le stockage sur disque local (backend `local`) est réservé au développement. |
| 7 | SQL vs NoSQL | **APPLIES** | L'intégrité ACID relationnelle couvrant le stock, les devis, les identités patients et les autorisations médecins impose PostgreSQL plutôt que NoSQL. |
| 8 | Indexation | **APPLIES** | Prise en charge de la file inbox/outbox sur chemin critique, index uniques partiels, traces de corrélation du journal de traçabilité et jointures en requête unique (zéro N+1) vérifiés via `EXPLAIN`. |
| 9 | Transactions ACID | **APPLIES** | Validation du devis atomique, décrémentation du stock, remplacement d'autorisation et validations inbox/outbox avec déclencheurs DB et `FOR UPDATE`. |
| 10 | Réplication | **DEFERRED / UNVERIFIED** | PostgreSQL primaire unique dans Docker en local ; Cloud SQL HA en production + sauvegardes PITR + exercice de restauration requis avant la mise en production. |
| 11 | Partitionnement (*Sharding*) | **N/A** | Le jeu de données reste très en deçà des limites d'un nœud PostgreSQL unique ; le *sharding* briserait les contraintes relationnelles multi-lignes. À réévaluer au-delà de 500 Go ou > 5 000 TPS d'écritures soutenues. |
| 12 | Hachage cohérent | **N/A** | Aucun anneau de cache partitionné ni nœud de stockage fragmenté n'existe dans ce monolithe modulaire. |
| 13 | Théorème CAP | **APPLIES** | Cœur PostgreSQL privilégiant CP (`503` en cas de perte DB) couplé à une gestion fermée par défaut (*fail-closed*) en état `UNKNOWN` lors des partitions réseau avec l'API Meta. |
| 14 | Cohérence à terme | **APPLIES** | Convergence asynchrone webhook→inbox→worker→outbox→accusé de statut Meta, fonction `reconcile()` monotone et réconciliation explicite par le médecin des états `UNKNOWN`. |
| 15 | Consensus | **APPLIES** | Délègue la coordination exclusivement aux verrous de ligne PostgreSQL (`FOR UPDATE SKIP LOCKED`), verrous consultatifs transactionnels (`pg_advisory_xact_lock`) et jetons de bail ; aucun consensus artisanal. |
| 16 | Files de messages | **APPLIES** | Inbox/outbox PostgreSQL durable avec ordonnancement par fil, expiration de bail, délai exponentiel avec gigue (*jitter*), file des messages en échec bornée par `worker_max_attempts` (`state='failed'`) et plafond webhook à `1 MiB`. |
| 17 | Idempotence | **APPLIES** | Clé unique `(business_id, provider_message_id)` en inbox, `action_key` en outbox, `idempotency_key` + `ReportReceipt` pour les transmissions médicales et accusés de statut monotones (prévention des doublons). |
| 18 | Microservices | **N/A** | Monolithe modulaire assumé avec frontières de paquets strictes et processus worker distinct ; un découpage ajouterait des modes de défaillance de transactions distribuées sans besoin de volumétrie. |
| 19 | Disjoncteurs logiciels | **APPLIES** | Les appels LLM IA sortants utilisent un disjoncteur logiciel (`CircuitBreaker` : `closed/open/half_open`) + repli déterministe ; les disjoncteurs logiciels pour WhatsApp Cloud API et GCS sont `DEFERRED` (délais d'expiration + nouvelles tentatives outbox `NotSent`/`UNKNOWN` déjà actifs). |
| 20 | Observabilité | **APPLIES** | Journaux JSON structurés avec corrélation `X-Request-ID`, `/health` + `/ready`, table immuable `audit_events` ; métriques Prometheus et traçage OTel différés au déploiement Cloud Run. |
