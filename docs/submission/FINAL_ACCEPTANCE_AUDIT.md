# Audit final d'acceptation technique

- **Projet :** Predylics — Plateforme WhatsApp Agentique
- **Dépôt GitHub :** https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform
- **Branche :** `main`
- **Périmètre de l'audit :** Vérification indépendante fondée sur des preuves par rapport au cahier des charges technique initial dans [TEST TECHINIQUE.md](../../TEST%20TECHINIQUE.md) et aux règles du dépôt dans [AGENTS.md](../../AGENTS.md).

---

## 1. Matrice de traçabilité des exigences

Statuts autorisés : `IMPLÉMENTÉ ET TESTÉ` · `IMPLÉMENTÉ MAIS NON VÉRIFIÉ EN CONDITIONS RÉELLES` · `PARTIELLEMENT IMPLÉMENTÉ` · `DOCUMENTÉ / PROPOSÉ` · `NON IMPLÉMENTÉ`.

### A. Livraison générale, Terraform et CI/CD

| Exigence | Fichier source / Ressource | Test ou preuve | Statut | Limitation restante |
| --- | --- | --- | --- | --- |
| Lien vers le dépôt GitHub et cartographie des livrables | [README.md](../../README.md), [AGENTS.md](../../AGENTS.md) | 136 fichiers suivis sur `origin/main` ; zéro lien cassé, zéro chemin local spécifique à une machine, zéro secret exposé | **IMPLÉMENTÉ ET TESTÉ** | Le dépôt est actuellement privé ; l'évaluateur doit recevoir un accès avant la revue. |
| Distinction entre commandes testées et étapes proposées | [README.md](../../README.md), [DEPLOYMENT_GUIDE.md](../operations/DEPLOYMENT_GUIDE.md), [PRODUCTION_READINESS.md](../operations/PRODUCTION_READINESS.md) | Séparation explicite des vérifications exécutées par rapport aux étapes `Proposé / NON EXÉCUTÉ` dans la documentation | **IMPLÉMENTÉ ET TESTÉ** | Aucune. |
| Terraform GCP paramétré (`project`, `region`, `image`) | [infra/main.tf](../../infra/main.tf), [infra/variables.tf](../../infra/variables.tf), [infra/outputs.tf](../../infra/outputs.tf), [infra/versions.tf](../../infra/versions.tf) | `terraform -chdir=infra fmt -check -recursive`, `init -backend=false`, `validate` (`Success!`) | **IMPLÉMENTÉ MAIS NON VÉRIFIÉ EN CONDITIONS RÉELLES** | `terraform apply` volontairement NON EXÉCUTÉ ; aucune ressource GCP provisionnée. |
| Service applicatif + identité d'exécution explicite | `google_cloud_run_v2_service.api` lié à `google_service_account.runtime.email` dans [infra/main.tf](../../infra/main.tf) | Vérifié par `terraform validate` et `test_dockerfile_and_terraform_align_on_gcs_packaging_and_private_bucket_config` | **IMPLÉMENTÉ MAIS NON VÉRIFIÉ EN CONDITIONS RÉELLES** | Non déployé sur GCP. |
| Ressources complémentaires (worker, Cloud SQL, migrations, observabilité / supervision) | Commentaires dans [infra/main.tf](../../infra/main.tf), [infra/README.md](../../infra/README.md), [DEPLOYMENT_GUIDE.md](../operations/DEPLOYMENT_GUIDE.md) | Documentées avec les rôles, les frontières réseau privées VPC/IAM et l'amorçage en deux étapes de Secret Manager | **DOCUMENTÉ / PROPOSÉ** | Hors périmètre de l'évaluation technique ; non provisionné. |
| Pipeline CI/CD avec événements, jobs, dépendances et conditions d'arrêt | [.github/workflows/ci.yml](../../.github/workflows/ci.yml), [.github/workflows/deploy.yml](../../.github/workflows/deploy.yml), [CI_CD.md](../operations/CI_CD.md) | Parité CI complète vérifiée localement (`ruff`, `pip check`, Alembic `0001`–`0005`, `pytest` PG 17, Terraform, durcissement Docker) | **IMPLÉMENTÉ MAIS NON VÉRIFIÉ EN CONDITIONS RÉELLES** | L'exécution hébergée sur GitHub `50868965118` n'a pas pu démarrer en raison de la limite de facturation/dépenses du compte GitHub sur les dépôts privés ; `deploy.yml` NON EXÉCUTÉ. |

### B. Exercice 1 — Assistant de commande WhatsApp PIOLET

| Exigence | Fichier source / Ressource | Test ou preuve | Statut | Limitation restante |
| --- | --- | --- | --- | --- |
| Fil de discussion WhatsApp unique + numéro professionnel configurable | `src/predylics/whatsapp/events.py`, `src/predylics/config.py`, `src/predylics/messaging/ingress.py` | `tests/integration/test_piolet.py`, `tests/integration/test_whatsapp_cloud.py`, répétition réelle sur bac à sable Meta | **IMPLÉMENTÉ ET TESTÉ** | La répétition réelle a utilisé le numéro de test du bac à sable Meta (`+1 (555) 201-6486`) ; validation WABA de production hors périmètre. |
| Catalogue initial (`STD` 3 m² 9,20 € / 40, `HYD` 3 m² 14,80 € / 12, `MINI` 1,5 m² 8,90 € / 20) | `src/predylics/orders/models.py`, `src/predylics/orders/seed.py` | `tests/integration/test_orders.py`, `tests/integration/test_piolet.py` | **IMPLÉMENTÉ ET TESTÉ** | Aucune. |
| Conversation exacte d'origine : `7 m² STD` -> 3 plaques (27,60 €) -> `5 HYD` plaques (74,00 €, remplace le Devis 1) -> `Je valide le devis 2` -> `"Votre commande est confirmée !"` (`HYD : 12 -> 7`) | `src/predylics/orders/language.py`, `src/predylics/orders/service.py`, `src/predylics/orders/persistence.py` | `test_reference_journey_and_duplicate_confirmations` (PG 17), `test_piolet_cloud_text_voice_llm_scenarios_and_status_webhooks`, et répétition anonymisée sur bac à sable Meta réel (`devis : 1-3 STD superseded, 4 HYD confirmed ; HYD=7, STD=40`) | **IMPLÉMENTÉ ET TESTÉ** | Un seul produit par demande ; pas de panier multi-lignes. |
| Calcul distinct surface vs nombre de plaques : `5 m² HYD` -> 2 plaques (29,60 €) vs `5 plaques HYD` (74,00 €) | `src/predylics/orders/service.py`, `src/predylics/orders/language.py` | `tests/orders/test_language.py`, `tests/integration/test_whatsapp_cloud.py` | **IMPLÉMENTÉ ET TESTÉ** | Aucune. |
| Levée d'ambiguïté, invalidation de devis et annulation explicite | `src/predylics/orders/service.py`, `src/predylics/orders/handler.py` | `test_clarifications_and_cancellation`, `test_superseded_queued_quote_is_never_sent` | **IMPLÉMENTÉ ET TESTÉ** | Pas de tâche automatique d'expiration TTL des devis. |
| Validation du devis explicite et réservation du stock atomique sous concurrence (zéro réservation avant confirmation) | `src/predylics/orders/persistence.py`, `src/predylics/orders/service.py` | `tests/integration/test_orders.py`, `tests/integration/test_piolet.py` (rejette `"Oui"`, les négations, les devis obsolètes et la double confirmation concurrente) | **IMPLÉMENTÉ ET TESTÉ** | Aucune. |
| IA optionnelle strictement bornée (ne peut contrôler ni les prix, ni le stock, ni la confirmation) | `src/predylics/orders/interpretation.py`, `src/predylics/ai/{nvidia,tokenrouter}.py` | `tests/orders/test_interpretation.py`, `tests/ai/test_nvidia.py`, `tests/ai/test_tokenrouter.py` | **IMPLÉMENTÉ MAIS NON VÉRIFIÉ EN CONDITIONS RÉELLES** | Extraction HTTP réelle via NVIDIA / TokenRouter NON EXÉCUTÉE (requêtes HTTP simulées + contrôle de configuration hors ligne vérifiés). |
| Récupération, décodage et transcription vocale (STT) en français des messages audio entrants | `src/predylics/whatsapp/audio.py`, `src/predylics/ai/speech.py` | `tests/ai/test_speech.py`, `tests/whatsapp/test_cloud_client.py`, plus vérification locale de bout en bout avec `faster-whisper==1.2.1` + `Systran/faster-whisper-base` sur un véritable audio français Ogg/Opus (`7 m² STD` -> 3 plaques, `27,60 €`) | **IMPLÉMENTÉ MAIS NON VÉRIFIÉ EN CONDITIONS RÉELLES** | Aucune note vocale envoyée depuis un téléphone réel via Meta Cloud API n'a été enregistrée durant la répétition sur bac à sable (le texte et les PDF l'ont été). |
| Démonstration WhatsApp réelle avec numéro configurable | [DEMO_GUIDE.md](DEMO_GUIDE.md), `docs/assets/demo-piolet-whatsapp.png`, `docs/assets/demo-medical-whatsapp.png`, `predylics-whatsapp-demo.mp4` local | Base PostgreSQL locale de répétition vérifiée indépendamment : 9/9 lignes `inbox` et 8/8 lignes `outbox` portent de véritables identifiants Meta `wamid.HBgM...`, 24 `status_receipts` Meta (`8 sent`, `8 delivered`, `8 read`), confirmation `HYD : 12->7` et `Delivery.status=SENT` pour le workflow médical. Captures anonymisées intégrées au dépôt ; MP4 (`65,7 s`, `3,12 Mo`) vérifié image par image sans aucune fuite de données personnelles. | **IMPLÉMENTÉ ET TESTÉ** | Couvre les messages texte PIOLET et les PDF médicaux P01/P02 sur le bac à sable Meta réel ; note vocale mobile non incluse dans la vidéo ; le fichier `.mp4` est ignoré par Git et doit être transmis séparément ou partagé avec l'évaluateur. |

### C. Exercice 2 — Automatisation sécurisée du workflow médical et console `/doctor`

| Exigence | Fichier source / Ressource | Test ou preuve | Statut | Limitation restante |
| --- | --- | --- | --- | --- |
| Réception du bilan PDF sur WhatsApp et résolution de l'expéditeur vérifié (noms de profil non vérifiés ignorés) | `src/predylics/prescriptions/handler.py`, `src/predylics/whatsapp/events.py`, `src/predylics/prescriptions/identity.py` | `test_unregistered_sender_never_fetches_media`, `test_medical_workflow.py`, `test_whatsapp_cloud.py` | **IMPLÉMENTÉ ET TESTÉ** | Repose sur l'authentification des webhooks Meta. |
| Validation PDF, empreinte SHA-256 et jeux d'essai synthétiques exacts (`bilan-P01/P02`, `ordonnance-P01/P02`) | `src/predylics/storage/pdf.py`, PDF synthétiques à la racine | `tests/prescriptions/test_pdf_and_storage.py`, `test_fixture_pairs_p01_and_p02_end_to_end_and_cross_patient_rejection` (P01->P01, P02->P02, P01<->P02 rejetés) | **IMPLÉMENTÉ ET TESTÉ** | Extraction texte PDF uniquement (pas d'OCR pour images numérisées) ; jeux d'essai synthétiques uniquement. |
| Configuration par le médecin sans modification du code source (numéro de contact médecin E.164, Meta Phone Number ID, ordonnances PDF) | `src/predylics/api/medical.py`, `src/predylics/api/doctor_console.py`, `src/predylics/api/console/`, `migrations/versions/0005_doctor_contact_number.py` | `tests/prescriptions/test_doctor_console.py`, `tests/integration/test_doctor_console_flow.py` (vérifie la persistance PostgreSQL et la séparation stricte en 3 axes entre contact médecin, Meta Phone Number ID et numéro WhatsApp du patient ; aucune exposition des jetons fournisseur) | **IMPLÉMENTÉ ET TESTÉ** | Utilise des jetons médecin SHA-256 à haute entropie + sessions chiffrées `HttpOnly` ; la production nécessite OIDC/MFA. |
| Sécurité de session et navigateur de la console `/doctor` (`HttpOnly`, `SameSite=Strict`, CSRF, CSP, aucun `localStorage`) | `src/predylics/api/doctor_session.py`, `src/predylics/api/doctor_console.py`, `src/predylics/api/console/app.js` | `test_doctor_console_serves_five_sections_with_strict_security_headers`, `test_session_cookie_roundtrip_tamper_and_csrf_verification`, `test_doctor_session_csrf_and_three_distinct_whatsapp_settings` (vérifie `403 csrf_validation_failed`, rejet inter-origines et invalidation immédiate lors de la révocation du médecin) | **IMPLÉMENTÉ ET TESTÉ** | Pas de limiteur de débit intégré sur `/api/medical/session/login` (utiliser Cloud Armor / la limitation de débit du proxy inverse en production). |
| Revalidation en 7 points avant transmission du document, prévention des doublons, concurrence et réconciliation `UNKNOWN` | `src/predylics/prescriptions/dispatch.py`, `src/predylics/prescriptions/service.py`, `src/predylics/messaging/models.py` | `tests/integration/test_medical_workflow.py`, `tests/integration/test_prescriptions.py` (bloque les autorisations du patient révoquées après mise en file ; `idempotency_key` et `ReportReceipt` uniques ; `TimeoutError` -> `UNKNOWN` avec zéro nouvelle tentative aveugle) | **IMPLÉMENTÉ ET TESTÉ** | Aucune dans le périmètre local/PostgreSQL. |
| Isolation sans IA du workflow médical | `src/predylics/prescriptions/`, `src/predylics/storage/`, `src/predylics/api/{medical,doctor_session,doctor_console}.py` | Test d'import AST `test_medical_and_storage_modules_never_import_ai_or_llm_providers` + espion d'exécution `test_medical_pipeline_never_invokes_order_ai_providers` | **IMPLÉMENTÉ ET TESTÉ** | Aucune. |
| Stockage privé (`LocalPrivateStorage` et `GoogleCloudStorageClient`) + parité de packaging Docker | `src/predylics/storage/{store,gcs}.py`, [Dockerfile](../../Dockerfile), [pyproject.toml](../../pyproject.toml) | `tests/prescriptions/test_gcs_storage.py`, vérification d'import dans le conteneur (`from google.cloud import storage` -> `GCS SDK available`), vérification de fermeture sécurisée dans le conteneur (`StorageError("gcs_credentials_unavailable")`), UID `10001`, 0 PDF/env/clé exposés | **IMPLÉMENTÉ MAIS NON VÉRIFIÉ EN CONDITIONS RÉELLES** | Stockage local entièrement testé ; SDK GCS vérifié avec SDK simulé et dans l'image Docker construite, mais lecture/écriture réelle sur bucket GCP NON EXÉCUTÉE. |

---

## 2. Constats de l'audit indépendant et corrections apportées

Aucun défaut bloquant ni aucune vulnérabilité de sécurité n'ont été relevés dans le comportement applicatif. Cinq points mineurs de cohérence documentaire ou de configuration ont été identifiés et corrigés au cours de cet audit :

1. **`.env.example` et `compose.yaml` :** Ajout de `MEDICAL_STORAGE_BUCKET` aux côtés de `MEDICAL_STORAGE_BACKEND` pour alignement avec `Settings.medical_storage_bucket`.
2. **`infra/README.md` et `docs/DEPLOYMENT_GUIDE.md` :** Suppression des notes obsolètes affirmant que `GoogleCloudStorageClient` n'était pas encore raccordé à `build_storage()` (il est désormais implémenté dans `src/predylics/storage/gcs.py` et intégré au `Dockerfile` via `.[gcs]`, tout en maintenant explicitement l'exécution sur bucket GCP réel comme NON EXÉCUTÉE).
3. **`docs/CI_CD.md` :** Alignement de la description du job `docker` sur le contrôle d'import du SDK GCS présent dans `.github/workflows/ci.yml`.

---

## 3. Résultats de la vérification automatisée (observés directement)

| Vérification | Commande | Résultat observé |
| --- | --- | --- |
| Migrations Alembic (`0001`–`0005`) | `alembic upgrade head`, `alembic check`, `alembic downgrade 0003`, `alembic upgrade head` (PG 17 jetable) | **RÉUSSI** (`No new upgrade operations detected`) |
| Suite complète de tests automatisés | `pytest -q` sur PostgreSQL 17 jetable | **RÉUSSI** — **235 réussis, 1 ignoré** (`190` unitaires + `45` intégration PostgreSQL ; `1` test de fumée WhatsApp en direct optionnel ignoré `tests/whatsapp/test_live_smoke.py`) |
| Analyse statique et formatage | `ruff check .` et `ruff format --check .` | **RÉUSSI** (`All checks passed!`, `108 files already formatted`) |
| Intégrité des dépendances | `pip check` (venv hôte et dans le conteneur `predylics:final-acceptance`) | **RÉUSSI** (`No broken requirements found`) |
| Configurations Docker Compose | `docker compose config --quiet` et `--profile simulation` | **RÉUSSI** |
| Image Docker de production | `docker build -t predylics:final-acceptance .` + audit d'exécution | **RÉUSSI** (UID `10001`, `GCS SDK available`, `build_storage()` sélectionne `GoogleCloudStorageClient` et échoue de manière sécurisée avec `gcs_credentials_unavailable` sans ADC, `0` fichier `.pdf`/`.env`/identifiant dans l'image) |
| Validation Terraform | `terraform -chdir=infra fmt -check -recursive`, `init -backend=false`, `validate` | **RÉUSSI** (`Success! The configuration is valid.`) |
| Analyse des secrets, chemins et liens du dépôt | Audit Python sur les 136 fichiers suivis et l'ensemble des documents Markdown | **RÉUSSI** (`0` secret détecté, `0` chemin Windows local, `0` lien Markdown cassé) |
| Exécution CI hébergée sur GitHub | `gh run list` (`50868965118`) | **BLOQUÉ (Facturation/Quota)** — La limite de dépenses du compte a empêché le démarrage des jobs ; la parité CI locale a réussi à 100 % |
| GCP réel / `terraform apply` / LLM réel | — | **NON EXÉCUTÉ** (volontairement exclu par périmètre de sécurité) |

---

## 4. Verdict final

**Verdict : `PRÊT POUR SOUMISSION AVEC LIMITATIONS DOCUMENTÉES`**

Toutes les exigences obligatoires de [TEST TECHINIQUE.md](../../TEST%20TECHINIQUE.md) — Exercice 1 (assistant de commande déterministe PIOLET, flux exact `7 m² STD` -> `5 HYD` -> validation du devis, architecture vocale/IA, démonstration réelle sur bac à sable Meta WhatsApp Cloud API), Exercice 2 (automatisation sécurisée sans IA du workflow médical PDF avec les jeux d'essai synthétiques P01/P02 et la configuration médecin sans modification de code via `/doctor` et `/api/medical/*`), Terraform GCP paramétré (`infra/main.tf`) et CI/CD GitHub Actions — sont implémentées, vérifiées par 235 tests réussis sur PostgreSQL 17 et documentées de manière transparente. Les limitations documentées se limitent strictement aux éléments cloud ou externes payants non exécutés (limite de facturation des runners hébergés GitHub, `terraform apply` / bucket GCS réel, appels API NVIDIA/TokenRouter réels, enregistrement d'une note vocale depuis un téléphone réel via Meta et attribution d'un accès évaluateur au dépôt GitHub privé).
