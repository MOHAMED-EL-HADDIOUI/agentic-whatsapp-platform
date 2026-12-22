# Manifeste de publication GitHub — Predylics

- **Dépôt :** `https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform` (`main`, privé)
- **Commits locaux préservés (en avance sur `origin/main` `487d926`) :** `e4bfdae`, `4670ce3`, `30a5711`
- **Objet :** Classification précise de chaque fichier de l'espace de travail afin que GitHub héberge un dépôt d'ingénierie propre et reproductible, exempt de binaires volumineux, de rendus temporaires, de prompts personnels ou de secrets.

---

## A. Fichiers sources, infrastructure et tests requis — À COMMITER

| Chemin / Motif | Objet |
| --- | --- |
| `pyproject.toml`, `alembic.ini`, `Dockerfile`, `.dockerignore`, `compose.yaml`, `.env.example`, `.gitignore` | Packaging reproductible Python 3.12, build de conteneur multi-étapes, pile Compose et règles d'exclusion Git |
| `src/main.py`, `src/predylics/**` | Monolithe modulaire applicatif (`api`, `ai`, `audit`, `db`, `messaging`, `orders`, `prescriptions`, `storage`, `whatsapp`, `worker.py`, `config.py`, `logging.py`) |
| `tests/**` | Tests unitaires automatisés, garde-fous d'architecture (`tests/test_architecture.py`), tests de disjoncteur logiciel et d'évaluation IA (`tests/ai/test_circuit_and_eval.py`) et tests d'intégration PostgreSQL 17 |
| `migrations/**` | `env.py` Alembic et migrations PostgreSQL 17 réversibles `0001`–`0005` |
| `infra/{main,variables,outputs,versions}.tf`, `infra/.terraform.lock.hcl`, `infra/.gitignore`, `infra/README.md` | Socle Terraform GCP paramétré + fichier de verrouillage des fournisseurs (`hashicorp/google` `6.50.0`) |
| `.github/workflows/{ci,deploy}.yml` | Workflows GitHub Actions de CI et de déploiement manuel via WIF |
| `bilan-P01.pdf`, `ordonnance-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P02.pdf` | Jeux d'essai synthétiques fournis, conservés à la racine conformément à `AGENTS.md` et référencés par 5 suites de tests (exclus de l'image Docker de production via `.dockerignore`) |

## B. Documentation projet requise — À COMMITER

| Répertoire | Fichiers |
| --- | --- |
| Racine | `README.md`, `AGENTS.md`, `TEST TECHINIQUE.md` *(énoncé technique original ; conservé comme référence suivie)* |
| `docs/exercises/` | `EXERCISE_1_PIOLET.md`, `EXERCISE_2_MEDICAL.md` |
| `docs/architecture/` | `design-brief.md`, `architecture-overview.md`, `architecture-audit.md`, `architecture-compliance-matrix.md`, `system-design-20-concepts.md`, `ai-engineering-audit.md`, `architecture-decisions.md`, `security-and-reliability.md`, `risk-register.md`, plus les documents de référence de Phase 1 (`architecture.md`, `data-mapping.md`, `requirements-analysis.md`, `implementation-plan.md`) |
| `docs/operations/` | `PRODUCTION_READINESS.md`, `DEPLOYMENT_GUIDE.md`, `SECURITY_REVIEW.md`, `CI_CD.md` |
| `docs/submission/` | `FINAL_ACCEPTANCE_AUDIT.md`, `REQUIREMENTS_TRACEABILITY.md`, `DEMO_GUIDE.md`, `SUBMISSION_SUMMARY.md`, `VIDEO_AUDIT.md`, `VIDEO_STORYBOARD.md`, `PRESENTATION_AUDIT.md`, `VIDEO_AND_PRESENTATION_FINAL_REPORT.md`, `GITHUB_PUBLICATION_MANIFEST.md`, `REPOSITORY_ORGANIZATION_REPORT.md` |

> **Note sur le recouvrement documentaire :** Les documents de planification de Phase 1 (`docs/architecture/{architecture,data-mapping,requirements-analysis,implementation-plan}.md`) sont conservés dans `docs/architecture/` pour la traçabilité historique sans être dupliqués dans la navigation principale de `README.md` ; `docs/architecture/architecture-overview.md` et `docs/submission/REQUIREMENTS_TRACEABILITY.md` font foi comme références courantes.

## C. Preuves légères anonymisées — À COMMITER UNIQUEMENT SI RÉFÉRENCÉES

Les 5 fichiers restants dans `docs/assets/` sont légers, assainis (zéro donnée personnelle ni jeton) et explicitement intégrés dans `README.md` ou `docs/submission/DEMO_GUIDE.md` :
- `docs/assets/demo-piolet-whatsapp.png`
- `docs/assets/demo-medical-whatsapp.png`
- `docs/assets/hero-banner.svg`
- `docs/assets/dual-workflow-flow.svg`
- `docs/assets/pulse-divider.svg`

## D. Livrables recruteur strictement locaux — NE PAS COMMITER

Conservés intacts (vérifiés par empreintes SHA-256 identiques) dans le répertoire ignoré par Git `.local/deliverables/` en vue d'un envoi direct par e-mail au recruteur ou d'un téléversement sur une GitHub Release privée :
- `.local/deliverables/predylics-whatsapp-demo.mp4` *(original intact)* — SHA-256 `78C1968A2E818FC3752022187F65211F1C31623CE2A6B0CE36DA778F6866F214`
- `.local/deliverables/predylics-technical-demo-final.mp4` *(vidéo de démonstration finale)* — SHA-256 `3A27BCCC1B56406067A1DB4659A4EE055174A4392F7E8633C5771B114491CB4C`
- `.local/deliverables/Predylics_Technical_Presentation.pptx` *(original intact)* — SHA-256 `F926DE2877DD193E146757E5D0DF736D3D1EFBAB777D065D1DB6FF87A612E679`
- `.local/deliverables/Predylics_Technical_Presentation_Final.pptx` *(présentation finale)* — SHA-256 `4D1D676BF99ACB30C94251343AFFB2065EFA160B9AD15D40C5322F35588F475B`

> **Variantes françaises locales (`-FR.mp4` / `-FR.srt` / `_FR.pptx`) :** Les déclinaisons françaises éventuelles de la vidéo, des sous-titres et du support de présentation (par exemple `.local/deliverables/*-FR.mp4`, `.local/deliverables/*-FR.srt`, `.local/deliverables/*_FR.pptx`) relèvent de la même catégorie locale ignorée par Git et ne doivent jamais être commitées dans l'historique Git.

## E. Artefacts temporaires de développement et référentiels d'audit personnels — NE PAS COMMITER

- **Rendus d'aperçu et montages locaux (`.local/previews/`, ignorés par Git) :**
  - `.local/previews/video-audit-montage.png`
  - `.local/previews/video-final-thumbnail.png`
  - `.local/previews/presentation-montage.png`
  - `.local/previews/presentation-slides/slide_01.png` – `slide_14.png`
- **Référentiels personnels d'audit (`.local/reference/`, ignorés par Git, conservés inchangés) :**
  - `.local/reference/System Design Compliance Protocol.md` (SHA-256 `894668CCF59718040E4DBE0D67F06988E007DE1B8C10BF0A37D42D788911076B`)
  - `.local/reference/Five-Layer Architecture Compliance Audit & Refactoring.md` (SHA-256 `E306DEBCE048252B064150066136FEBA5DF9783777BF442D95F7FEBC2DC72F14`)

## F. Secrets, données privées et sorties de build — NE JAMAIS COMMITER

Exclus via `.gitignore` et vérifiés à l'aide de `git check-ignore -v` :
- `.env`, `.env.*` (sauf `.env.example`), `*.pem`, `*.key`, `*credentials*.json`, `*service-account*.json`, `/secrets/`
- `.venv/`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `.ruff_cache/`, `.impeccable/`
- `/storage/`, `/uploads/`, `/data/`, `/voice-notes/`, `/speech-models/` *(remarque : `src/predylics/storage/` n'est PAS ignoré)*
- `infra/.terraform/`, `*.tfstate*`, `*.tfvars`, `*.tfplan`, `tfplan` *(remarque : `infra/.terraform.lock.hcl` EST suivi)*

---

## Audit du répertoire racine (fichiers spéciaux ou inattendus)

Chaque fichier présent à la racine du dépôt est intentionnel et justifié :
- `README.md`, `AGENTS.md`, `TEST TECHINIQUE.md` — points d'entrée principaux pour l'évaluateur et énoncé original du test.
- `bilan-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P01.pdf`, `ordonnance-P02.pdf` — jeux d'essai synthétiques requis à la racine par `AGENTS.md` et 5 modules de test.
- `pyproject.toml`, `alembic.ini`, `Dockerfile`, `.dockerignore`, `compose.yaml`, `.env.example`, `.gitignore` — manifestes standards du projet.
- Zéro `.mp4`, zéro `.pptx`, zéro fichier de prompt de référence et zéro rendu temporaire ne subsistent à la racine du dépôt.
