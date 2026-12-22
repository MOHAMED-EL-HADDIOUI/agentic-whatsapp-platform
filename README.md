<div align="center">

![Predylics — Plateforme WhatsApp Agentique](docs/assets/hero-banner.svg)

<p>
  <a href="#exercice-1--assistant-de-commande-whatsapp-piolet">Exercice 1 (PIOLET)</a> &nbsp;·&nbsp;
  <a href="#exercice-2--automatisation-médicale-et-transmission-sécurisée-dordonnances">Exercice 2 (Médical)</a> &nbsp;·&nbsp;
  <a href="#architecture-générale">Architecture</a> &nbsp;·&nbsp;
  <a href="#installation-et-configuration">Installation</a> &nbsp;·&nbsp;
  <a href="#tests-et-validations">Tests</a> &nbsp;·&nbsp;
  <a href="#documentation-technique">Documentation</a>
</p>

</div>

![Séparateur](docs/assets/pulse-divider.svg)

# Predylics — Plateforme WhatsApp Agentique

## 1. Présentation du projet

**Predylics** est un monolithe modulaire **Python 3.12 / FastAPI / PostgreSQL 17** qui implémente les deux exercices d’automatisation WhatsApp définis dans l’énoncé d’origine [TEST TECHINIQUE.md](TEST%20TECHINIQUE.md) (en respectant [AGENTS.md](AGENTS.md)) sur un socle transactionnel commun (*inbox* / *outbox* durable) — avec une frontière stricte, vérifiée par tests AST et d’exécution, entre l’assistant de commande assisté par IA (Exercice 1) et le workflow médical 100 % déterministe sans IA (Exercice 2).

## 2. Architecture générale

![Architecture transactionnelle bi-voie Predylics](docs/assets/dual-workflow-flow.svg)

Les deux exercices partagent la réception webhook, la persistance PostgreSQL 17, la file transactionnelle et le client Meta WhatsApp Cloud API sans duplication, tout en maintenant une séparation stricte entre les couches métier et la frontière IA (vérifiée automatiquement dans [tests/test_architecture.py](tests/test_architecture.py)) :

- **Infrastructure partagée :** `src/main.py`, `src/predylics/api/{webhook,status,errors,dependencies}.py`, `src/predylics/db/`, `src/predylics/messaging/`, `src/predylics/whatsapp/`, `src/predylics/audit/`, `src/predylics/worker.py`.
- **Spécifique Exercice 1 (PIOLET) :** `src/predylics/orders/`, `src/predylics/ai/` (adaptateurs LLM optionnels avec disjoncteur logiciel + reconnaissance vocale locale `faster-whisper`).
- **Spécifique Exercice 2 (Workflow médical) :** `src/predylics/prescriptions/`, `src/predylics/storage/`, `src/predylics/api/{medical,doctor_console,doctor_session}.py`, `src/predylics/api/console/`.

Voir [Vue d’ensemble de l’architecture](docs/architecture/architecture-overview.md) pour la cartographie complète en cinq couches et les diagrammes Mermaid de flux.

![Séparateur](docs/assets/pulse-divider.svg)

## 3. Exercice 1 — Assistant de commande WhatsApp PIOLET

Guide complet et matrice de traçabilité : [docs/exercises/EXERCISE_1_PIOLET.md](docs/exercises/EXERCISE_1_PIOLET.md).

### Catalogue initial (`python -m predylics.orders.seed`)

| SKU | Produit | Surface / plaque | Prix unitaire | Stock initial |
| :---: | --- | :---: | :---: | :---: |
| `STD` | Standard | 3 m² | 9,20 € | 40 |
| `HYD` | Hydrofuge grand format | 3 m² | 14,80 € | 12 |
| `MINI` | Hydrofuge compacte | 1,5 m² | 8,90 € | 20 |

### Parcours de référence vérifiés

| Demande client | Calcul déterministe | Résultat |
| --- | --- | --- |
| *« Il me faut sept mètres carrés de plaques standard. »* | `ceil(7 / 3) = 3` plaques × `9,20 €` | **Devis 1 · 27,60 €** (`0` stock réservé) |
| *« J’ai besoin de cinq mètres carrés de plaques HYD. »* | `ceil(5 / 3) = 2` plaques × `14,80 €` | **29,60 €** (`0` stock réservé — distinct de 5 plaques) |
| *« Non, finalement cinq plaques hydrofuges grand format. »* | `5` plaques × `14,80 €` | **Devis 2 • Remplace le devis 1 · 74,00 €** (`Devis 1` invalidé en `superseded`) |
| *« Je valide le devis 2 »* | Validation du devis stricte + verrous `FOR UPDATE` | **« Votre commande est confirmée ! »** (`HYD : 12 → 7`) |
| *« Oui »* seul / *« Je valide le devis 1 »* / négation | Rejeté par la grammaire stricte et le verrou de version | `0` stock réservé |

> **Frontière IA et voix :** `faster-whisper` transcrit localement les notes vocales Ogg/Opus (décodées via FFmpeg en tube isolé), et les adaptateurs optionnels `NVIDIA` / `TokenRouter` résolvent uniquement les descriptions produit ambiguës sur un fragment reconstruit sans données personnelles derrière un disjoncteur logiciel. L’IA ne contrôle jamais les prix, les quantités, le stock ni la validation du devis.

## 4. Exercice 2 — Automatisation médicale et transmission sécurisée d’ordonnances

Guide complet et matrice de traçabilité : [docs/exercises/EXERCISE_2_MEDICAL.md](docs/exercises/EXERCISE_2_MEDICAL.md).

- **Garantie Zéro-IA :** des tests AST transitifs et des tests d’exécution prouvent qu’aucun module accessible depuis `prescriptions`, `storage` ou `/doctor` n’importe ni n’invoque de LLM, d’embeddings ou de reconnaissance vocale.
- **Identité et validation PDF :** résout l’identifiant d’expéditeur Meta vérifié (`from`) vers une inscription patient E.164 active **avant** tout téléchargement de média ; rejette les fichiers non PDF, chiffrés, surdimensionnés ou contenant du contenu actif (`/JavaScript`, `/OpenAction`, etc.) ; vérifie l’identifiant clinique et l’empreinte SHA-256 de façon déterministe.
- **Isolation exacte des jeux d’essai fournis :** `bilan-P01.pdf → ordonnance-P01.pdf` et `bilan-P02.pdf → ordonnance-P02.pdf` ; tout croisement `P01 ↔ P02`, expéditeur inconnu, autorisation en attente/révoquée/remplacée ou doublon déclenche **zéro envoi**.
- **Revalidation avant envoi et sécurité `UNKNOWN` :** 7 invariants sont revalidés sous verrou PostgreSQL immédiatement avant la transmission du document ; tout délai expiré ambigu passe à l’état `UNKNOWN` (aucune nouvelle tentative aveugle) pour réconciliation manuelle par le médecin.

### Console médecin intégrée (`/doctor` — *Espace Médecin*)

Interface web HTML/CSS/JS sans dépendance Node.js/React servie par FastAPI (`src/predylics/api/doctor_console.py`), permettant au médecin de tout configurer sans modifier le code source, le SQL ni les variables d’environnement :

- **5 sections :** *Patients*, *Ordonnances*, *Autorisations*, *Configuration* et *Historique & traçabilité* (incluant la réconciliation des envois `UNKNOWN`).
- **Séparation stricte en 3 paramètres WhatsApp :** le numéro de contact médecin (E.164, migration `0005`), le *Meta Business Phone Number ID* et les numéros WhatsApp patients sont distincts ; les jetons fournisseur restent exclusivement côté serveur.
- **Durcissement navigateur :** cookies Fernet `HttpOnly; SameSite=Strict` vérifiés en direct sur la ligne `Doctor` non révoquée, jeton `X-CSRF-Token` uniquement en mémoire JS, CSP stricte (`script-src 'self'`, `frame-ancestors 'none'`), aucun `localStorage`, aucun `innerHTML`, aucune URL publique de PDF.

## 5. Technologies utilisées

- **Backend :** Python 3.12, FastAPI, Uvicorn, Pydantic v2, `httpx`, `cryptography`, `pypdf`
- **Base de données :** PostgreSQL 17, SQLAlchemy 2.0 (async + `asyncpg`), Alembic (`0001`–`0005`), déclencheurs PL/pgSQL d’immuabilité
- **IA et audio (Exercice 1 uniquement) :** adaptateurs `NVIDIA` / `TokenRouter` + `faster-whisper` local et FFmpeg
- **Conteneurisation, cloud et CI/CD :** Docker multi-étape non-root (`UID 10001`, extra `[gcs]`), Terraform GCP (`hashicorp/google ~> 6.0`, verrouillé via `infra/.terraform.lock.hcl`), GitHub Actions (`ci.yml`, `deploy.yml`)

## 6. Installation et configuration

```powershell
# 1. Créer l'environnement Python 3.12 et installer les dépendances
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 2. Préparer la configuration locale (ne jamais commiter .env)
Copy-Item .env.example .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Toutes les valeurs sensibles et numéros sont configurés par variables d’environnement (modèles dans [.env.example](.env.example)) :
- **Base de données :** `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
- **WhatsApp Cloud API :** `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_API_VERSION`, `WHATSAPP_WEBHOOK_BASE_URL`, `MESSAGE_ENCRYPTION_KEY`
- **Coffre médical et authentification médecin :** `MEDICAL_STORAGE_BACKEND` (`local` ou `gcs`), `MEDICAL_STORAGE_DIR`, `MEDICAL_STORAGE_BUCKET`, `DOCTOR_BOOTSTRAP_TOKEN`
- **IA optionnelle (commandes uniquement) :** `NVIDIA_API_KEY`, `NVIDIA_BASE_URL`, `MODEL_NVIDIA`, `TOKENROUTER_API_KEY`, `TOKENROUTER_MODEL`

## 7. Exécution locale

```powershell
# Démarrer PostgreSQL 17, appliquer les migrations, charger le catalogue et lancer l'API (vérifié localement)
docker compose up -d --wait db
alembic upgrade head
python -m predylics.orders.seed
uvicorn main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log

# Créer un médecin pour la console http://127.0.0.1:8000/doctor
python -m predylics.prescriptions.manage create-doctor --username dr.alice --display-name "Dr Alice"

# Worker en simulation hors ligne (par défaut) ou mode WhatsApp Cloud API explicite
python -m predylics.worker --once
# python -m predylics.worker --transport whatsapp --speech-model speech-models/fr
```

## 8. Tests et validations

```powershell
# Tests unitaires, garde-fous d'architecture et évaluation IA (hors ligne, vérifié)
pytest -q --ignore=tests/integration

# Suite complète sur une base PostgreSQL 17 jetable (vérifié)
$env:PREDYLICS_TEST_URL = "postgresql+asyncpg://predylics:<password>@127.0.0.1:5432/predylics_test"
try { pytest -q } finally { Remove-Item Env:PREDYLICS_TEST_URL }

# Qualité, dépendances, migrations, Terraform et Docker (vérifié)
ruff check .
ruff format --check .
pip check
alembic upgrade head; alembic check
terraform -chdir=infra fmt -check -recursive; terraform -chdir=infra validate
docker compose config --quiet; docker build -t predylics:local .
```

| Vérification | Résultat observé | Portée / nuance factuelle |
| --- | --- | --- |
| Suite complète `pytest -q` (PostgreSQL 17) | **257 réussis, 1 ignoré** (`212` unitaires/garde-fous/IA + `45` intégration PG 17) | `1` test smoke WhatsApp en direct ignoré par défaut (`WHATSAPP_LIVE_TESTS=false`) |
| Garde-fous d’architecture (`tests/test_architecture.py`) | **PASS** (`0` cycle, `0` SQL/ORM en API, `0` dépendance HTTP inverse, `0` import IA transitif médical) | Intégré à `.github/workflows/ci.yml` |
| Ruff / `pip check` / Alembic `0001–0005` | **PASS** (`0` avertissement, `0` dérive de schéma) | Vérifié sur PostgreSQL 17 jetable |
| Image Docker de production (`Dockerfile`) | **PASS** (`UID 10001`, `google-cloud-storage` installé, `0` PDF/`.env`) | Construction multi-étape Python 3.12 |
| Terraform GCP (`infra/main.tf`) | **PASS** (`fmt`, `init -backend=false`, `validate`) | `terraform apply` volontairement non exécuté |
| STT français local (`faster-whisper-base`) | **PASS** (Ogg/Opus local `7 m² STD → 3 plaques, 27,60 €`) | Note vocale téléphone en direct sur Meta non exécutée |
| Répétition Meta WhatsApp Sandbox (`LIVE_WHATSAPP`) | **PASS** (PIOLET devis 3→4 confirmé ; `bilan-P01.pdf → prescription.pdf` ouvert P01 ; `bilan-P02.pdf` soumis depuis P01) | Rejets locaux (`patient_identifier_mismatch`), doublons et `P02 → P02` vérifiés en `LOCAL_SIMULATION` / `AUTOMATED_TEST` |

## 9. Démonstrations vidéo

Captures anonymisées issues de la répétition sur Meta WhatsApp Cloud API Sandbox (`LIVE_WHATSAPP`, données fictives uniquement ; les motifs de rejet serveur et les transitions de stock sont établis en `LOCAL_SIMULATION` et `AUTOMATED_TEST`) :

| Exercice 1 — Assistant de commande PIOLET | Exercice 2 — Workflow médical (jeux fictifs P01/P02) |
| --- | --- |
| ![Démonstration WhatsApp PIOLET](docs/assets/demo-piolet-whatsapp.png) | ![Démonstration WhatsApp Médical](docs/assets/demo-medical-whatsapp.png) |

Les **deux démonstrations vidéo françaises indépendantes** (une dédiée à l’Exercice 1 PIOLET, une dédiée à l’Exercice 2 Médical, `1920×1080`, `30 fps`, voix française et sous-titres `.srt`), ainsi que la vidéo unifiée V2 corrigée, sont **remises séparément hors du dépôt Git** afin de garder le dépôt léger et centré sur le code reproductible :

- **Rapport des deux démonstrations indépendantes FR (référence actuelle) :** [demo/DEMO-REPORT.md](demo/DEMO-REPORT.md)
- **Scénarios détaillés (storyboards) :** [Exercice 1 — PIOLET (19 plans)](demo/scripts/ex1-storyboard.md) · [Exercice 2 — Médical (20 plans)](demo/scripts/ex2-storyboard.md)
- **Audits vidéo de référence :** [Audit vidéo français V2 (`PASS`)](docs/submission/VIDEO_AUDIT_FR_V2.md) · [Audit indépendant de cohérence (V1 → remédié en V2 et en deux vidéos séparées)](docs/submission/DEMONSTRATION_CONSISTENCY_AUDIT.md)
- **Niveaux de preuve distingués dans chaque support :** `LIVE_WHATSAPP`, `LOCAL_SIMULATION`, `AUTOMATED_TEST`, `STATIC_SCREENSHOT` et `UNVERIFIED`.

## 10. Présentation PowerPoint

La **présentation technique complète en français** (`14` diapositives 16:9 avec captures réelles `/doctor`, extraits de code authentiques et notes de présentation en français) est **remise séparément hors du dépôt Git** :

- **Audit de la présentation française :** [FRENCH_PRESENTATION_AUDIT.md](docs/submission/FRENCH_PRESENTATION_AUDIT.md) · [Section PowerPoint de l’audit indépendant (`PASS_WITH_MINOR_ISSUES`)](docs/submission/DEMONSTRATION_CONSISTENCY_AUDIT.md#3-audit-du-powerpoint-fran%C3%A7ais)

## 11. Documentation technique

| Catégorie | Documents clés |
| --- | --- |
| **Exercices** | [Exercice 1 — PIOLET](docs/exercises/EXERCISE_1_PIOLET.md) · [Exercice 2 — Médical](docs/exercises/EXERCISE_2_MEDICAL.md) · [Énoncé d’origine](TEST%20TECHINIQUE.md) |
| **Démonstrations (référence actuelle)** | [Rapport des deux démonstrations FR](demo/DEMO-REPORT.md) · [Storyboard Ex. 1](demo/scripts/ex1-storyboard.md) · [Storyboard Ex. 2](demo/scripts/ex2-storyboard.md) · [Audit vidéo V2 (`PASS`)](docs/submission/VIDEO_AUDIT_FR_V2.md) · [Audit indépendant de cohérence](docs/submission/DEMONSTRATION_CONSISTENCY_AUDIT.md) · [Audit PowerPoint FR](docs/submission/FRENCH_PRESENTATION_AUDIT.md) |
| **Architecture & IA** | [Note de cadrage](docs/architecture/design-brief.md) · [Vue d’ensemble](docs/architecture/architecture-overview.md) · [Audit 5 couches](docs/architecture/architecture-audit.md) · [Matrice de conformité](docs/architecture/architecture-compliance-matrix.md) · [20 concepts System Design](docs/architecture/system-design-20-concepts.md) · [Audit d’ingénierie IA](docs/architecture/ai-engineering-audit.md) · [Décisions (ADR)](docs/architecture/architecture-decisions.md) · [Sécurité & fiabilité](docs/architecture/security-and-reliability.md) · [Registre des risques](docs/architecture/risk-register.md) |
| **Opérations & Cloud** | [Guide de déploiement](docs/operations/DEPLOYMENT_GUIDE.md) · [Terraform GCP](infra/README.md) · [Pipeline CI/CD](docs/operations/CI_CD.md) · [Revue de sécurité](docs/operations/SECURITY_REVIEW.md) · [Préparation production](docs/operations/PRODUCTION_READINESS.md) |
| **Soumission & Audits** | [Synthèse de soumission](docs/submission/SUBMISSION_SUMMARY.md) · [Audit d’acceptation final](docs/submission/FINAL_ACCEPTANCE_AUDIT.md) · [Traçabilité des exigences](docs/submission/REQUIREMENTS_TRACEABILITY.md) · [Guide de démonstration](docs/submission/DEMO_GUIDE.md) · [Manifeste GitHub](docs/submission/GITHUB_PUBLICATION_MANIFEST.md) · [Rapport d’organisation](docs/submission/REPOSITORY_ORGANIZATION_REPORT.md) · [Rapport de localisation FR](docs/submission/FRENCH_LOCALIZATION_REPORT.md) |

## 12. Limitations connues et état de préparation à la production

- **Éléments non exécutés en direct :** `terraform apply`, déploiement GCP réel (Cloud Run, bucket GCS privé, Cloud SQL HA/PITR et test de restauration), appels réseau payants NVIDIA/TokenRouter, notes vocales depuis un téléphone réel sur Meta, test de coupure d’instance en charge derrière répartiteur de charge.
- **CI hébergée GitHub :** 100 % des vérifications CI passent localement ; l’exécution GitHub Actions hébergée (`50868965118`) n’a pas démarré en raison d’une limite de facturation du compte sur dépôt privé.
- **Prérequis avant mise en production réelle (`P1`) :** limitation de débit périmétrique partagée (Cloud Armor / Redis), séparation des rôles PostgreSQL (runtime DML vs migrations DDL), Cloud SQL HA/PITR, métriques/alertes Cloud Monitoring (dont alertes sur `UNKNOWN`), fédération OIDC/MFA médecins, chiffrement KMS CMEK et évaluation réglementaire formelle (RGPD / HDS / HIPAA).
