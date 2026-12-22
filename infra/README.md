# Fondation Terraform GCP (`infra/`)

Ce répertoire définit l'infrastructure Google Cloud Platform représentative de **Predylics — Plateforme WhatsApp agentique**.

> **Statut :** Validé localement avec `terraform fmt -check -recursive`, `terraform init -backend=false` et `terraform validate`. Aucune ressource GCP n'a été provisionnée (`terraform apply` n'a PAS été exécuté).

## Ressources provisionnées dans `main.tf`

| Ressource | Rôle | Contrôles de sécurité |
| --- | --- | --- |
| `google_service_account.runtime` | Identité dédiée d'exécution Cloud Run | Rôles restreints au moindre privilège uniquement (`logging.logWriter`, `secretAccessor` par secret, `storage.objectUser` par bucket). Aucun rôle projet Editor/Owner. |
| `google_storage_bucket.medical_documents` | Stockage privé des PDF médicaux | `uniform_bucket_level_access = true`, `public_access_prevention = "enforced"`, gestion des versions d'objets activée, `force_destroy = false`, clés UUID opaques uniquement. |
| `google_secret_manager_secret.app` | Conteneurs de secrets (zéro valeur dans Git) | `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `MESSAGE_ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, plus `NVIDIA_API_KEY` / `TOKENROUTER_API_KEY` optionnels derrière des indicateurs booléens. |
| `google_cloud_run_v2_service.api` | API webhook et API médecin authentifiée | Lié explicitement via `template.service_account`, CPU/RAM/mise à l'échelle bornés, sondes de démarrage et de vivacité sur `/health`, références de variables d'environnement Secret Manager. |

## Architecture de production complémentaire (Documentée / Proposée)

- **Worker d'arrière-plan :** Service Cloud Run v2 privé (entrée interne, `min_instance_count = 1`, `cpu_idle = false`) exécutant `python -m predylics.worker --transport whatsapp` sous un compte de service worker distinct au moindre privilège.
- **Cloud SQL PostgreSQL 17 :** Instance IP privée rattachée via Direct VPC Egress / Private Services Access avec sauvegardes quotidiennes automatisées et restauration à un instant donné.
- **Migrations de base de données :** Cloud Run Job (`alembic upgrade head`) exécuté avant le déploiement d'une nouvelle révision API/worker.
- **Observabilité :** Journaux JSON structurés vers Cloud Logging (zéro jeton, payload brut ou contenu PDF) et alertes Cloud Monitoring sur `/ready`, le retard des files et les transmissions en état `UNKNOWN`.

## Commandes de validation locale (Aucun identifiant cloud requis)

```powershell
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

## Séquence proposée d'amorçage Secret Manager et de planification (Non exécutée)

> **Important :** `infra/main.tf` crée intentionnellement **uniquement les conteneurs de secrets** Secret Manager (aucune ressource `google_secret_manager_secret_version`) afin qu'aucune valeur secrète n'entre dans Git ni dans l'état Terraform. Comme Cloud Run référence `version = "latest"`, les versions initiales des secrets doivent exister avant que Cloud Run ne crée sa première révision. Le `Dockerfile` de production installe `".[gcs]"` (`google-cloud-storage`) et relie `GoogleCloudStorageClient` lorsque `MEDICAL_STORAGE_BACKEND = "gcs"` ; la vérification live sur bucket GCP reste NOT RUN tant que l'infrastructure n'est pas appliquée à un vrai projet GCP.

Séquence d'amorçage en trois étapes pour un projet GCP réel :

```powershell
# Step 1: Create only the Secret Manager containers (no values in Terraform)
terraform -chdir=infra apply -target=google_secret_manager_secret.app -var="project_id=<project>" -var="container_image=<image>"

# Step 2: Populate initial secret versions out-of-band (never commit values)
printf '%s' '<value>' | gcloud secrets versions add predylics-staging-whatsapp-app-secret --data-file=-
# Repeat for whatsapp-access-token, whatsapp-verify-token, message-encryption-key, postgres-password

# Step 3: Plan and apply the full infrastructure (including Cloud Run)
terraform -chdir=infra plan -var="project_id=<project>" -var="container_image=<image>"
```
