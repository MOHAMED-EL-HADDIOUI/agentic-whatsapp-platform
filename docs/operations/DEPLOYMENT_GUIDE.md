# Guide de déploiement (Docker local et Google Cloud Platform)

**Projet :** Predylics — Plateforme WhatsApp agentique

> **Important :** Les commandes marquées **Vérifié localement** ont été exécutées lors de la phase 2.8. Les commandes marquées **Proposé (non exécuté)** nécessitent votre propre projet Google Cloud, un compte Meta Business et une autorisation explicite.

## 1. Déploiement Docker local (Vérifié)

### Construire et vérifier l'image durcie (PowerShell)

```powershell
docker build -t predylics:local .
docker run --rm --entrypoint id predylics:local -u
# Expected output: 10001 (non-root)
```

### Exécuter via Docker Compose (Stack locale proposée)

1. Copier `.env.example` vers `.env` et renseigner `POSTGRES_PASSWORD` (ainsi que les clés de messagerie en cas d'activation des webhooks) :

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

2. Valider la configuration Compose et démarrer les services :

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m predylics.orders.seed
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
```

3. Worker de simulation hors ligne optionnel :

```powershell
docker compose --profile simulation up -d --build api worker
docker compose --profile simulation down
```

## 2. Architecture Google Cloud Platform (Proposé — Non provisionné)

```mermaid
flowchart LR
    Meta["Meta WhatsApp Cloud API"] -->|"HTTPS POST (HMAC-SHA256)"| CR_API["Cloud Run API\n(predylics-api)"]
    Doctor["Client Médecin"] -->|"HTTPS Bearer Auth"| CR_API
    CR_API -->|"VPC privé"| SQL[("Cloud SQL\nPostgreSQL 17")]
    CR_API -->|"IAM restreint"| GCS[("Bucket GCS privé\n(PDF médicaux)")]
    CR_API -->|"Secret Accessor restreint"| SM["Secret Manager"]
    Worker["Cloud Run Worker\n(min=1, interne)"] -->|"VPC privé"| SQL
    Worker -->|"IAM restreint"| GCS
    Worker -->|"HTTPS Graph API"| Meta
    Worker -.->|"Commandes uniquement (Optionnel)"| AI["NVIDIA / TokenRouter"]
```

### Prérequis GCP obligatoires

1. Activer les APIs : `run.googleapis.com`, `secretmanager.googleapis.com`, `storage.googleapis.com`, `artifactregistry.googleapis.com`, `sqladmin.googleapis.com`, `iam.googleapis.com`.
2. Créer un dépôt Docker Artifact Registry et pousser un digest d'image immuable.
3. Configurer l'état distant Terraform (bucket GCS avec gestion des versions et accès uniforme).
4. Provisionner une instance privée Cloud SQL PostgreSQL 17 et exécuter `alembic upgrade head` via un Cloud Run Job dédié avant d'ouvrir le trafic.
5. Amorcer d'abord les conteneurs Secret Manager (`terraform apply -target=google_secret_manager_secret.app`) et alimenter les versions initiales des secrets hors bande via `gcloud secrets versions add` (jamais via des fichiers `.tfvars` dans Git) afin que les références `version = "latest"` de Cloud Run se résolvent dès la première révision :
   - `WHATSAPP_ACCESS_TOKEN`
   - `WHATSAPP_VERIFY_TOKEN`
   - `WHATSAPP_APP_SECRET`
   - `MESSAGE_ENCRYPTION_KEY`
   - `POSTGRES_PASSWORD`
   - Optionnels (uniquement lorsque `enable_nvidia_ai=true` ou `enable_tokenrouter_ai=true`) : `NVIDIA_API_KEY`, `TOKENROUTER_API_KEY`
6. `MEDICAL_STORAGE_BACKEND=gcs` est relié à `GoogleCloudStorageClient` (`src/predylics/storage/gcs.py`), installé dans le `Dockerfile` de production via `".[gcs]"` et utilisant Application Default Credentials (le compte de service d'exécution Cloud Run). Exécuter une vérification live en préproduction sur le bucket privé provisionné avant tout trafic de production (l'accès live au bucket GCP n'a PAS été exécuté).

### Workflow Terraform (`infra/`)

**Validation locale (Vérifié) :**

```powershell
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

**Plan et application cloud (Proposé — NOT RUN) :**

```powershell
terraform -chdir=infra init
terraform -chdir=infra plan `
  -var="project_id=<your-gcp-project>" `
  -var="region=europe-west1" `
  -var="environment=staging" `
  -var="container_image=europe-west1-docker.pkg.dev/<project>/<repo>/predylics@sha256:<digest>"
# Review plan carefully before applying:
# terraform -chdir=infra apply
```

## 3. Bascule du webhook Meta (Proposé)

1. Pointer l'URL de callback webhook du Meta App Dashboard vers `https://<cloud-run-or-custom-domain>/webhooks/whatsapp`.
2. Définir `WHATSAPP_VERIFY_TOKEN` et s'abonner au champ `messages`.
3. Confirmer que le défi `GET /webhooks/whatsapp` réussit sans journaliser les paramètres de requête.
4. Exécuter `python -m predylics.whatsapp.smoke` (d'abord à blanc, puis en mode opt-in `--send` avec `WHATSAPP_LIVE_TESTS=true` vers un destinataire de test synthétique).
