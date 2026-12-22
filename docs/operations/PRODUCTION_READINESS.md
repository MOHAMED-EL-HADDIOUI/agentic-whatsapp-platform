# Guide de maturité de production et d'observabilité

**Projet :** Predylics — Plateforme WhatsApp agentique

Ce document définit la maturité opérationnelle, les métriques de supervision, les seuils d'alerte et des classifications honnêtes de maturité. Aucune certification de production ni conformité réglementaire de santé n'est revendiquée.

## 1. Matrice de maturité des composants

| Composant | Classification | Notes |
| --- | --- | --- |
| API FastAPI et console `/doctor` (`/health`, `/ready`, `/webhooks/whatsapp`, `/api/medical/*`, `/doctor`) | **IMPLEMENTED AND TESTED** | Vérifié par tests unitaires et d'intégration PostgreSQL 17 (sessions chiffrées `HttpOnly`, CSRF, CSP, zéro `localStorage`). |
| Schéma PostgreSQL et migrations Alembic (`0001`–`0005`) | **IMPLEMENTED AND TESTED** | Vérifié par `upgrade head`, `alembic check`, downgrade `0003`, ré-upgrade. |
| Boîtes entrante/sortante transactionnelles, baux, fencing, réconciliation de statut | **IMPLEMENTED AND TESTED** | Vérifié sur workers concurrents, baux expirés et protection contre le rejeu. |
| Assistant de commande PIOLET : établissement déterministe de devis, remplacement, annulation, réservation du stock atomique | **IMPLEMENTED AND TESTED** | Vérifié pour `7 m² STD` (3 panneaux, €27.60), `5 m² HYD` (2 panneaux, €29.60), `5 panneaux HYD` (€74.00) et concurrence. |
| Workflow médical déterministe (identité, validation PDF, stockage privé, authentification médecin, révocation avant envoi, réconciliation `UNKNOWN`) | **IMPLEMENTED AND TESTED** | Vérifié hors ligne avec les 4 fixtures synthétiques fournies et zéro appel IA/LLM. |
| Client WhatsApp Cloud API (`src/predylics/whatsapp/client.py`, `audio.py`, `smoke.py`) | **IMPLEMENTED & LIVE-REHEARSED (SANDBOX TEXT & PDF)** | Vérifié avec des transports HTTP Graph API simulés ET lors d'une répétition live sur la sandbox Meta Cloud API (commande texte, webhooks de statut, téléchargement PDF et transmission du document d'ordonnance PDF) ; le pipeline local `faster-whisper` audio Ogg/Opus vers devis a été vérifié hors ligne. |
| Adaptateurs IA et reconnaissance vocale optionnels (`NVIDIA`, `TokenRouter`, `faster-whisper` local) | **IMPLEMENTED (SPEECH VERIFIED LOCALLY; LLM MOCKED)** | `faster-whisper==1.2.1` + `Systran/faster-whisper-base` vérifié de bout en bout sur un véritable fichier audio français Ogg/Opus ; `NVIDIA` et `TokenRouter` vérifiés via HTTP simulé et contrôles de configuration hors ligne. |
| Client de stockage privé GCS (`CloudObjectStorage` + `GoogleCloudStorageClient`) | **IMPLEMENTED & UNIT-TESTED (NOT LIVE-VERIFIED)** | L'adaptateur concret `google-cloud-storage` (`src/predylics/storage/gcs.py`, extra optionnel `[gcs]`) applique `if_generation_match=0`, le verrouillage de génération, la vérification SHA-256 et zéro ACL/URL publique ; câblé dans `build_storage()` et vérifié via tests SDK simulés (`test_gcs_storage.py`). Exécution sur bucket GCP live NOT RUN. |
| Image Docker multi-étapes durcie | **IMPLEMENTED AND TESTED** | Vérifié localement via `docker build`, UID non-root `10001`, zéro PDF/secret/dépendance de dev dans l'image. |
| Fondation Terraform GCP (`infra/`) | **IMPLEMENTED AND VALIDATED (NOT APPLIED)** | Le HCL définit Cloud Run v2 API, un compte de service d'exécution dédié, un bucket GCS privé et des conteneurs de secrets Secret Manager (sans versions initiales). Validé par `terraform fmt -check`, `init -backend=false`, `validate` ; `terraform apply` NOT RUN. |
| CI/CD GitHub Actions (`.github/workflows/ci.yml`, `deploy.yml`) | **IMPLEMENTED (REMOTE RUN BLOCKED BY ACCOUNT BILLING)** | Toutes les étapes CI ont réussi localement ; l'exécution distante GitHub `50868965118` n'a pas démarré en raison d'une restriction de facturation/limite de dépense du compte GitHub sur les dépôts privés. `deploy.yml` manuel NOT RUN. |
| Déploiement du worker Cloud Run, provisionnement Cloud SQL, KMS CMEK, SIEM/SOC | **DOCUMENTED / PROPOSED** | Hors périmètre de l'évaluation technique. |
| Conformité réglementaire santé (HDS / DPIA RGPD / BAA HIPAA) | **NOT IMPLEMENTED** | Nécessite une évaluation juridique et sécurité avant toute utilisation sur de vrais patients. |

## 2. Exigences de supervision et d'observabilité en production

Les journaux JSON structurés sont émis par `predylics.logging` avec `timestamp`, `level`, `logger`, `event` et un champ sûr optionnel `error_type`. Les journaux ne contiennent **jamais** de jetons d'accès, mots de passe, payloads WhatsApp bruts, numéros de téléphone, transcriptions ou contenus PDF.

| Domaine | Métrique / Signal | Source | Alerte recommandée |
| --- | --- | --- | --- |
| Santé applicative | `GET /health` HTTP 200 | Sondes Cloud Run / contrôle de disponibilité | Alerte après 3 réponses consécutives différentes de 200. |
| Connectivité base de données | `GET /ready` HTTP 200 (`SELECT 1` borné par `READINESS_TIMEOUT`) | Contrôle de disponibilité Cloud Monitoring | Escalade immédiate en cas de HTTP 503. |
| Santé du worker | Battement de cœur worker / événement de log `storage_failure` | Journaux du worker et redémarrages de conteneurs | Alerte en l'absence de cycle de polling ou en cas de `storage_failure` répété. |
| Latence de traitement webhook | Latence P95 sur `POST /webhooks/whatsapp` | Métriques de requêtes Cloud Run | Alerte si P95 > 2 s (Meta déclenche une nouvelle tentative sur les webhooks lents). |
| File entrante (`inbox`) | Nombre et âge des lignes `inbox` dans `state = 'pending'` | Requête SQL de supervision | Alerte si le message le plus ancien en attente dépasse 60 s. |
| File sortante (`outbox`) | Nombre et âge des lignes `outbox` dans `state = 'pending'` | Requête SQL de supervision | Alerte si l'entrée la plus ancienne en attente dépasse 60 s. |
| États de transmission WhatsApp | Répartition de `outbox.state` + `status_receipts.status` (`accepted`, `sent`, `delivered`, `read`, `failed`, `unknown`) | Base de données / journal de traçabilité | Alerte en cas de hausse du taux `failed` (> 5 % sur 15 min). |
| Réconciliation des transmissions `UNKNOWN` | Nombre de `deliveries` avec `status = 'UNKNOWN'` ou `outbox.state = 'unknown'` | Base de données / `GET /api/medical/deliveries?status=UNKNOWN` | **Alerte opérateur immédiate** ; jamais de nouvelle tentative automatique. |
| Échecs de traitement de documents médicaux | `audit_events` où `action IN ('report_validate', 'identity_match', 'dispatch_eligibility', 'medical_dispatch')` et `outcome IN ('rejected', 'blocked', 'failed')` | Table `audit_events` | Alerte sur pic inhabituel ou sur tout `digest_mismatch`. |
| Échecs d'authentification | HTTP `401` / `403` sur `/api/medical/*` et `/webhooks/whatsapp` | Reverse proxy / métriques Cloud Run | Alerte en cas de pic de force brute ou d'altération de signature. |
| Échecs d'autorisation | `audit_events` avec `reason_code IN ('authorization_revoked', 'authorization_superseded', 'patient_identifier_mismatch')` | Table `audit_events` | Suivi quotidien des anomalies pour revue médicale. |

## 3. Procédures opérationnelles (Runbooks)

- **Réconcilier une transmission du document médical en état `UNKNOWN` :** Inspecter le tableau de bord fournisseur / `status_receipts` sur la fenêtre de corrélation, vérifier si le patient a reçu le PDF, puis appeler `POST /api/medical/deliveries/{delivery_id}/reconcile` avec `confirmed_sent` ou `confirmed_not_sent` et une note pour le journal de traçabilité.
- **Effectuer la rotation du numéro WhatsApp Business du médecin :** Appeler `PUT /api/medical/config/business-number` en tant que médecin authentifié. Les `registrations` obsolètes sont révoquées atomiquement ; les patients doivent être réassociés sur le nouveau numéro avant la reprise de l'envoi automatique.
- **Arrêt d'urgence sur une ordonnance :** Appeler `POST /api/medical/authorizations/{authorization_id}/revoke` avec un motif. Même les transmissions déjà en file d'attente à l'état `PENDING` échoueront à la revalidation avant envoi et ne seront pas expédiées.
