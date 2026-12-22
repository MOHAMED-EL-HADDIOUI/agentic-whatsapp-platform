# Rapport final de publication GitHub — Predylics

> **Projet :** Predylics — Plateforme WhatsApp Agentique
> **Dépôt GitHub :** `https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform` (privé)
> **Branche cible :** `main`
> **Date de publication :** 22 décembre 2026

---

## 1. État Git et commits publiés

| Indicateur | Valeur vérifiée |
| --- | --- |
| Dépôt distant (`origin`) | `https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform.git` |
| Ancien `origin/main` avant publication | `487d926ce3f6a387dcec35ec8c819068404d7b62` |
| Commit de soumission finalisée publié | `670c7fb08b61a4774feb9cce4f1112918c367f5e` |
| Mode de publication | *Fast-forward* normal (`487d926..670c7fb`), zéro `push --force`, zéro réécriture d’historique |
| Objets distants vérifiés sur `main` (`670c7fb`) | `170` fichiers suivis (`0` chemin requis manquant, `0` média/secret interdit) |

### Commits poussés (ordre chronologique, historique antérieur préservé intact)

1. `e4bfdae` — `refactor: enforce five-layer boundaries, eliminate N+1 queries, and harden reliability`
2. `4670ce3` — `test: add five-layer architecture guardrails, AI circuit-breaker tests, and provider lockfile`
3. `30a5711` — `docs: add principal engineering architecture audit and 20-concept assessment`
4. `670c7fb` — `docs: finalize French technical assessment submission` (`53` fichiers : organisation `docs/`, localisation française intégrale, `demo/DEMO-REPORT.md`, `demo/scripts/ex1-storyboard.md`, `demo/scripts/ex2-storyboard.md`, `VIDEO_AUDIT_FR_V2.md`, `DEMONSTRATION_CONSISTENCY_AUDIT.md`, bandeaux d’archive historique et `.gitignore` consolidé)

---

## 2. Synthèse des livrables publiés sur GitHub

### Code source, tests, migrations et infrastructure
- **Application (`src/predylics/`) :** API FastAPI (`api/`, console médecin `/doctor`), couche base de données (`db/`), messagerie transactionnelle inbox/outbox (`messaging/`), adaptateur WhatsApp Cloud API (`whatsapp/`), assistant PIOLET (`orders/`, `ai/`), workflow médical Zéro-IA (`prescriptions/`, `storage/` incluant `gcs.py`), audit (`audit/`) et worker (`worker.py`).
- **Tests (`tests/`) :** unitaires, intégration PostgreSQL 17, évaluation IA / disjoncteur logiciel et 8 garde-fous d’architecture automatisés (`tests/test_architecture.py`).
- **Migrations (`migrations/versions/`) :** `0001` à `0005` vérifiées sans dérive de schéma.
- **Infrastructure & CI/CD :** `Dockerfile` (multi-étape Python 3.12, `UID 10001`, extra `[gcs]`), `.dockerignore`, `compose.yaml`, `.env.example`, `infra/{main,variables,outputs,versions}.tf`, `infra/.terraform.lock.hcl`, `infra/README.md`, `.github/workflows/{ci,deploy}.yml`.
- **Énoncé & jeux d’essai fictifs :** `TEST TECHINIQUE.md` préservé intact et les quatre PDF fictifs à la racine (`bilan-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P01.pdf`, `ordonnance-P02.pdf`).

### Présence confirmée des deux exercices
- **Exercice 1 — Assistant de commande WhatsApp PIOLET :** catalogue (`STD` 3 m² / 9,20 € / stock 40 ; `HYD` 3 m² / 14,80 € / stock 12 ; `MINI` 1,5 m² / 8,90 € / stock 20), calculs déterministes (`7 m² STD → 3 plaques = 27,60 €` ; `5 m² HYD → 2 plaques = 29,60 €` ; `5 plaques HYD → 74,00 €`), invalidation des devis remplacés, confirmation explicite et réservation atomique `FOR UPDATE` (`HYD : 12 → 7`). Documentation : [docs/exercises/EXERCISE_1_PIOLET.md](../exercises/EXERCISE_1_PIOLET.md) et [demo/scripts/ex1-storyboard.md](../../demo/scripts/ex1-storyboard.md).
- **Exercice 2 — Automatisation médicale Zéro-IA :** console médecin `/doctor` (configuration, inscription patients, dépôt PDF, autorisation/révocation), vérification d’expéditeur avant téléchargement, correspondance stricte `P01`/`P02`, blocage des croisements, prévention des doublons, réconciliation `UNKNOWN` et journal de traçabilité immuable. Documentation : [docs/exercises/EXERCISE_2_MEDICAL.md](../exercises/EXERCISE_2_MEDICAL.md) et [demo/scripts/ex2-storyboard.md](../../demo/scripts/ex2-storyboard.md).

### Documentation française & transparence des preuves
- `README.md` présente les deux exercices en français, sans aucun lien de téléchargement vers `.local/`, et explique la remise séparée des vidéos et du PowerPoint.
- Les rapports de démonstration actuels sont mis en avant ([demo/DEMO-REPORT.md](../../demo/DEMO-REPORT.md), [VIDEO_AUDIT_FR_V2.md](VIDEO_AUDIT_FR_V2.md), [DEMONSTRATION_CONSISTENCY_AUDIT.md](DEMONSTRATION_CONSISTENCY_AUDIT.md), [FRENCH_PRESENTATION_AUDIT.md](FRENCH_PRESENTATION_AUDIT.md)), tandis que les rapports antérieurs (V1 / version anglaise initiale) portent un bandeau explicite `Archive historique`.
- Distinction préservée entre `LIVE_WHATSAPP`, `LOCAL_SIMULATION`, `AUTOMATED_TEST`, `STATIC_SCREENSHOT` et `UNVERIFIED`.

---

## 3. Résultats complets de validation pré-publication

Toutes les vérifications ci-dessous ont été exécutées localement avant le push sur une base PostgreSQL 17 jetable (`predylics_final_pub`, supprimée après exécution) :

| Vérification | Commande exécutée | Résultat réel |
| --- | --- | --- |
| Suite complète & garde-fous | `pytest -q` (PostgreSQL 17, `WHATSAPP_LIVE_TESTS=false`) | **PASS** — **257 passed, 1 skipped** (`44,02 s`) |
| Lint | `ruff check .` | **PASS** — `All checks passed!` |
| Formatage | `ruff format --check .` | **PASS** — `141 files already formatted` |
| Cohérence dépendances | `python -m pip check` | **PASS** — `No broken requirements found.` |
| Migrations Alembic | `alembic upgrade head` & `alembic check` | **PASS** — `No new upgrade operations detected.` |
| Terraform GCP | `terraform -chdir=infra fmt -check -recursive`, `init -backend=false`, `validate` | **PASS** — `Success! The configuration is valid.` (`hashicorp/google v6.50.0`) |
| Docker Compose | `docker compose config --quiet` | **PASS** |
| Build Docker production | `docker build -t predylics:final-publication .` | **PASS** |
| Durcissement & exclusions image | Inspection conteneur `predylics:final-publication` | **PASS** — `UID=10001`, `GCS_OK=True`, `PDFs=0`, `ENVs=0` |
| Liens Markdown GitHub-safe | Contrôle de tous les `41` fichiers `.md` publiés | **PASS** — `0` lien cassé, `0` lien vers fichier ignoré, `0` référence `.local/` dans `README.md` |

---

## 4. Audit de sécurité, confidentialité et exclusions Git

- **Scan secrets & chemins personnels :** **0** correspondance sur l’ensemble des fichiers publiés (jetons Meta `EAA*`, clés `nvapi-*`, PAT GitHub `gh*_*`, clés privées PEM, numéros personnels, chemins absolus Windows `C:\Users\...`).
- **Fichiers PDF racine :** lecture directe via `pypdf` confirmant que les 4 PDF contiennent uniquement des données fictives (`EXERCICE 02 / DONNÉES FICTIVES / SIMULATION • SANS VALEUR MÉDICALE`).
- **Exclusion vérifiée des médias lourds et livrables locaux :** `0` fichier dans `.local/`, `0` `.mp4`, `0` `.pptx`, `0` `.srt`, `0` capture/audio de montage `demo/{videos,subtitles,screenshots,assets}/`, `0` `.env`, `0` `.tfstate`/`.tfplan` dans l’arborescence distante GitHub (`170` blobs vérifiés via l’API GitHub).
- **Livrables conservés localement pour remise séparée :** les deux démonstrations vidéo françaises (`demo/videos/ex1-piolet-order-assistant.mp4`, `demo/videos/ex2-medical-document-assistant.mp4`), leurs sous-titres (`demo/subtitles/ex1-fr.srt`, `ex2-fr.srt`), la vidéo unifiée V2 et la présentation PowerPoint française (`.local/deliverables/Predylics_Technical_Presentation_Final_FR.pptx`).

---

## 5. Statut GitHub Actions

- **Exécution déclenchée sur `670c7fb` :** Workflow `CI` — Run [`51169152276`](https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform/actions/runs/51169152276).
- **Statut observé (non masqué) :** **NON DÉMARRÉ / ÉCHEC FACTURATION COMPTE** — GitHub Actions a refusé de démarrer les jobs `Quality & Dependencies` et `Terraform Format & Validate` sur ce dépôt privé avec l’annotation officielle :
  > *« The job was not started because recent account payments have failed or your spending limit needs to be increased. Please check the 'Billing & plans' section in your settings. »*
- **Équivalence locale :** 100 % des commandes du workflow `.github/workflows/ci.yml` ont été exécutées et réussies localement (§ 3), mais la CI hébergée sur GitHub reste **non vérifiée** tant que la limite de facturation du compte n’est pas levée.

---

## 6. Statut final du répertoire de travail Git

Ce rapport est archivé sur `main` dans un commit documentaire dédié (`[skip ci]`) immédiatement après la vérification du push `670c7fb`, laissant l’arbre de travail local propre (`## main...origin/main`, zéro modification non suivie) tout en conservant tous les livrables multimédias en local hors Git.
