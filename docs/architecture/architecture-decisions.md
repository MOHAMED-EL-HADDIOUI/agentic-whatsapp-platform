# Predylics — Décisions d'architecture (ADR)

## ADR-001 : Monolithe modulaire avec processus worker séparé (plutôt que microservices)
- **Statut :** Accepté
- **Contexte :** Predylics sert deux domaines WhatsApp distincts (commerce PIOLET et automatisation du workflow médical) partageant l'ingestion de webhooks Meta, le chiffrement, le journal de traçabilité et la persistance PostgreSQL, à une échelle pilote ou de production non connue.
- **Décision :** Conserver un monolithe modulaire Python 3.12 unique (`src/predylics/`) structuré en paquets métier explicites (`orders`, `prescriptions`, `messaging`, `storage`, `ai`, `whatsapp`, `api`, `db`) avec deux points d'entrée d'exécution (`uvicorn main:create_app` pour l'entrée HTTP + `/doctor`, `python -m predylics.worker` pour l'exécution asynchrone). Imposer les frontières entre paquets par des tests AST automatisés (`tests/test_architecture.py`).
- **Conséquences :** Permet des transactions ACID mono-base (clôture inbox + écriture métier + intention outbox + événement de journal de traçabilité), un empaquetage CI/Docker simple et zéro surcoût de transactions distribuées. N'envisager l'extraction en services distincts que si PIOLET et le workflow médical exigent des périmètres d'accréditation réglementaire indépendants (par exemple une enclave HDS/HIPAA dédiée) ou des profils de mise à l'échelle indépendants.

## ADR-002 : PostgreSQL 17 comme base principale et file transactionnelle
- **Statut :** Accepté
- **Contexte :** Les deux workflows exigent une intégrité référentielle stricte, des contraintes d'unicité, une réservation du stock atomique, un cloisonnement de versions et l'immuabilité du journal de traçabilité.
- **Décision :** Standardiser sur PostgreSQL 17 avec SQLAlchemy 2 asynchrone (`asyncpg`), migrations Alembic (`0001`–`0005`), index uniques partiels (`uq_open_quote`, `uq_active_sender`, `uq_active_patient_grant`), verrous de ligne (`FOR UPDATE SKIP LOCKED`), verrous consultatifs transactionnels (`pg_advisory_xact_lock`) et déclencheurs PL/pgSQL d'immuabilité (`reject_snapshot_change`, `guard_authorization_transition`).
- **Conséquences :** Élimine les incohérences de double écriture entre les tables métier et un courtier externe ; offre une cohérence CP forte. Ne réévaluer l'ajout d'un courtier de messages dédié (ex. Cloud Pub/Sub ou RabbitMQ) que si le débit soutenu de file dépasse ~500 msgs/s ou si le CPU d'interrogation DB dépasse 15 %.

## ADR-003 : Workflow médical déterministe zéro-IA
- **Statut :** Accepté
- **Contexte :** Acheminer par erreur une ordonnance médicale au mauvais patient WhatsApp constitue un incident critique de sécurité patient et de confidentialité.
- **Décision :** Interdire tout LLM, agent IA, vecteur d'enchâssement (*embedding*) ou modèle vocal dans le workflow médical. L'identité se résout strictement à partir des identifiants d'expéditeur Meta vérifiés (`from` lié par clé HMAC à `Registration.sender_key`), les PDF sont validés structurellement et appariés de manière déterministe via des identifiants cliniques par regex et des empreintes SHA-256, et la transmission du document exige une `Authorization` explicite persistée par le médecin, revalidée sur 7 invariants sous verrou DB. Imposé par les tests AST transitifs (`tests/test_architecture.py`) et les tests d'isolation à l'exécution.
- **Conséquences :** Risque zéro d'hallucination dans le choix du destinataire ou de l'ordonnance ; auditabilité déterministe. Compromis : les bilans PDF scannés ou manuscrits non standards sans identifiant clinique extractible sont rejetés par sécurité (*fail-closed*) et soumis à revue médicale.

## ADR-004 : Règles commerciales déterministes encadrant l'extraction IA optionnelle
- **Statut :** Accepté
- **Contexte :** Les chefs de chantier francophones peuvent employer des formulations informelles, mais les prix, l'arrondi en panneaux, l'invalidation des devis et la réservation du stock ne doivent jamais halluciner.
- **Décision :** Maintenir toute l'arithmétique (arrondi supérieur `Decimal`, totaux en centimes entiers), le versionnage de devis, la validation du devis explicite (regex `CONFIRM`) et le verrouillage de stock dans du Python déterministe + PostgreSQL. Restreindre les adaptateurs LLM optionnels (`Nvidia`, `TokenRouter`) à la résolution de descriptions produit ambiguës à partir de fragments de descripteurs reconstruits sans PII, validés strictement par Pydantic + contrôle croisé catégorie/descripteurs + disjoncteur logiciel (`CircuitBreaker`) à échec rapide.
- **Conséquences :** Immunisé contre les injections de prompt cherchant à altérer prix, stock ou validation du devis ; le système reste pleinement opérationnel même lorsque les API LLM externes sont désactivées ou indisponibles.

## ADR-005 : Inbox/Outbox transactionnel avec sémantique d'envoi sûre `UNKNOWN`
- **Statut :** Accepté
- **Contexte :** Les webhooks Meta effectuent de nouvelles tentatives sur réponses lentes, et les envois sortants Graph API peuvent expirer après que Meta a déjà accepté la remise.
- **Décision :** Persister atomiquement les webhooks entrants dans `inbox` avant d'acquitter HTTP `200`, traiter via des workers cloisonnés par bail et écrire les intentions sortantes dans `outbox` (+ `deliveries` pour le workflow médical). N'effectuer de nouvelle tentative avec délai exponentiel et gigue que sur les échecs certains avant envoi (`NotSent` / `WhatsAppPreSendError`) ; basculer les délais expirés ambigus ou les baux d'envoi expirés vers `UNKNOWN` (jamais réessayés automatiquement), avec réconciliation manuelle par le médecin (`POST /api/medical/deliveries/{id}/reconcile`) et réconciliation monotone des accusés de statut Meta.
- **Conséquences :** Assure la prévention des doublons d'ordonnances et évite les doubles confirmations de commande lors de partitions réseau ; nécessite une surveillance opérationnelle des transmissions `UNKNOWN`.

## ADR-006 : Stockage documentaire privé à clé opaque (local + adaptateur GCS concret)
- **Statut :** Accepté
- **Contexte :** Les ordonnances et bilans PDF médicaux ne doivent jamais être accessibles publiquement, ni contenir de noms de patients dans les chemins d'objets, ni permettre des écrasements silencieux.
- **Décision :** Stocker les PDF via le protocole `DocumentStorage` adossé à `LocalPrivateStorage` (dév, `0o600`, `O_CREAT | O_EXCL`) ou `CloudObjectStorage` + `GoogleCloudStorageClient` (`src/predylics/storage/gcs.py`, empaqueté via `.[gcs]` dans `Dockerfile`), avec clés UUID opaques, création atomique exclusive (`if_generation_match=0`), `uniform_bucket_level_access`, `public_access_prevention = "enforced"`, initialisation ADC fermée par défaut et vérification SHA-256 à chaque lecture.
- **Conséquences :** Élimine les fuites d'URL publiques et les traversées de chemin ; un déploiement Cloud Run multi-instances en production impose `MEDICAL_STORAGE_BACKEND=gcs` (le disque local est réservé au développement).

## ADR-007 : Console `/doctor` servie par le serveur sans dépendance + sessions `HttpOnly` chiffrées
- **Statut :** Accepté
- **Contexte :** Les médecins ont besoin d'une interface pratique pour gérer patients, PDF, autorisations du patient et configuration WhatsApp sans modifier le code source, tout en gardant un déploiement minimal et sécurisé.
- **Décision :** Servir une console statique HTML/CSS/JS vanilla (`src/predylics/api/console/`) depuis FastAPI (`api/doctor_console.py`) avec CSP stricte (`script-src 'self'`, `frame-ancestors 'none'`), cookies Fernet `HttpOnly; SameSite=Strict` à séparation de domaine vérifiés en direct sur des lignes `Doctor` non révoquées, et jeton synchroniseur `X-CSRF-Token` conservé strictement en fermeture mémoire JS. Séparer le contact E.164 du médecin (`medical_settings.doctor_contact_e164`), le Meta Phone Number ID et les numéros des patients.
- **Conséquences :** Zéro chaîne de build Node.js/React ni inflation de la chaîne d'approvisionnement frontend ; aucune exposition d'identifiants dans `localStorage` ; sans état à travers les instances Cloud Run partageant `MESSAGE_ENCRYPTION_KEY`.
