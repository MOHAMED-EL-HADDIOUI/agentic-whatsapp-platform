# Architecture du pipeline CI/CD

**Projet :** Predylics — Plateforme WhatsApp agentique

Ce dépôt utilise GitHub Actions avec deux workflows strictement séparés : la vérification automatisée hors ligne (`.github/workflows/ci.yml`) et le déploiement GCP manuel soumis à approbation (`.github/workflows/deploy.yml`).

## 1. Pipeline CI automatisé (`.github/workflows/ci.yml`)

- **Déclencheurs :** `pull_request` et `push` vers `main`.
- **Permissions :** `contents: read` (moindre privilège).
- **Identifiants externes requis :** **Aucun.** `WHATSAPP_LIVE_TESTS` est figé à `"false"`. Les identifiants NVIDIA, TokenRouter, WhatsApp et GCP ne sont jamais utilisés en CI.

```mermaid
flowchart LR
    Q["quality\n(ruff lint/format + pip check)"] --> U["unit\n(pytest hors ligne)"]
    Q --> I["integration\n(PG 17 + Alembic + pytest)"]
    T["terraform\n(fmt + init -backend=false + validate)"] --> D["docker\n(compose config + build + vérification durcissement)"]
    U --> D
    I --> D
```

### Détail des jobs et conditions d'arrêt

| Job | Dépend de | Vérifications exécutées | Condition d'arrêt |
| --- | --- | --- | --- |
| `quality` | — | Configuration Python 3.12, `pip install -e ".[dev]"`, `ruff check .`, `ruff format --check .`, `pip check` | Échoue immédiatement en cas d'erreur de lint, de formatage ou d'arbre de dépendances cassé. |
| `unit` | `quality` | `pytest -q --ignore=tests/integration` | Échoue sur tout test unitaire en échec ; le test live opt-in reste ignoré. |
| `integration` | `quality` | Conteneur de service `postgres:17-bookworm`, `alembic upgrade head`, `alembic check`, `alembic downgrade 0003`, `alembic upgrade head`, `pytest -q tests/integration` | Échoue en cas de dérive de migration, d'erreur de retour arrière ou d'échec de tout test d'intégration PostgreSQL. |
| `terraform` | — | `terraform -chdir=infra fmt -check -recursive`, `init -backend=false`, `validate` | Échoue en cas de HCL non formaté ou de configuration de ressource GCP invalide. |
| `docker` | `unit`, `integration`, `terraform` | `docker compose config --quiet`, `docker build -t predylics:ci .`, vérification de l'UID conteneur `10001`, import `from google.cloud import storage` et zéro fichier `.pdf`/`.env` dans `/app` | Échoue si le build échoue, si le SDK GCS est absent, si le conteneur tourne en root ou si des fixtures/secrets fuitent dans les couches de l'image. |

## 2. Workflow de déploiement manuel (`.github/workflows/deploy.yml`)

- **Déclencheur :** `workflow_dispatch` **uniquement** (jamais déclenché par des pull requests ni par des fusions automatiques).
- **Porte d'approbation :** Utilise les environnements GitHub (`staging` / `prod`). Configurer les approbateurs requis sur l'environnement `prod` dans GitHub Settings -> Environments.
- **Authentification :** Utilise GCP **Workload Identity Federation** (`google-github-actions/auth@v2` avec `id-token: write`). Aucune clé JSON de compte de service à longue durée de vie n'est jamais utilisée ni stockée dans GitHub Secrets.
- **Valeur par défaut sûre :** `apply_terraform` est à `false` par défaut (exécution à blanc en mode plan uniquement).

### Variables d'environnement GitHub requises (pour le déploiement manuel uniquement)

À configurer dans GitHub Repository -> Settings -> Environments (`staging` / `prod`) :

- `GCP_PROJECT_ID`
- `GCP_REGION` (ex. `europe-west1`)
- `GCP_WIF_PROVIDER` (nom complet de la ressource Workload Identity Provider)
- `GCP_DEPLOY_SERVICE_ACCOUNT` (adresse e-mail du compte de service dédié au déploiement CI)
- `GCP_ARTIFACT_REPO` (nom du dépôt Docker Artifact Registry)
