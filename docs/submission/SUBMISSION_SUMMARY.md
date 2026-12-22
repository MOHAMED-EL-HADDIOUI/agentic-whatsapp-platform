# Synthèse de soumission pour l'évaluation technique

- **Titre du projet :** Predylics — Plateforme WhatsApp Agentique
- **Dépôt GitHub :** https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform
- **Branche par défaut :** `main`

## 1. Vue d'ensemble de l'architecture

Predylics est une plateforme modulaire Python 3.12 / FastAPI / PostgreSQL 17 composée de :
- **API HTTP (`src/main.py`, `src/predylics/api/`)** : Entrée des webhooks Meta WhatsApp (`GET`/`POST /webhooks/whatsapp`), sondes de disponibilité et d'aptitude (`/health`, `/ready`), API authentifiée de gestion médecin (`/api/medical/*`) et console web intégrée sans dépendance externe **Espace Médecin** (`/doctor`) dotée de sessions chiffrées `HttpOnly` et d'une protection CSRF.
- **Cœur de messagerie transactionnelle (`src/predylics/messaging/`)** : Boîte de réception et d'envoi (`inbox`/`outbox`) durable sous PostgreSQL avec prévention des doublons unique par fournisseur, ordonnancement par conversation, baux bornés avec jetons de garde (*fencing tokens*), charges utiles transitoires chiffrées avec Fernet et réconciliation des statuts de transmission du document et des messages (`accepted`, `sent`, `delivered`, `read`, `failed`, `unknown`).
- **Worker d'arrière-plan (`src/predylics/worker.py`)** : Traite les messages en file d'attente en dehors des transactions base de données, valide atomiquement les transitions métier et expédie les réponses via des transports enfichables (simulateur enregistreur hors ligne par défaut ; Meta Cloud API optionnel via `--transport whatsapp`).

## 2. Deux cas d'usage implémentés

1. **Assistant de commande de matériaux de construction PIOLET (`src/predylics/orders/`, `src/predylics/ai/`)** :
   - Traite les demandes WhatsApp françaises en texte et en vocal dans un unique fil de conversation.
   - Arrondi déterministe de surface en `Decimal` (`ceil(area / coverage)`) et tarification en centimes entiers sur `STD` (3 m², 9,20 €, stock 40), `HYD` (3 m², 14,80 €, stock 12) et `MINI` (1,5 m², 8,90 €, stock 20).
   - Calculs vérifiés : `7 m² STD = 3 plaques = 27,60 €` ; `5 m² HYD = 2 plaques = 29,60 €` ; `5 plaques HYD = 74,00 €`.
   - Toute modification marque immédiatement le devis précédent comme `superseded`. La réservation du stock décrémente l'inventaire atomiquement sous verrous de ligne PostgreSQL uniquement après une validation du devis explicite (`"Je valide le devis <N>"`).
   - Les adaptateurs optionnels d'IA (`NVIDIA` / `TokenRouter`) et de reconnaissance vocale (`faster-whisper`) sont strictement isolés dans `orders` et ne peuvent modifier ni les prix, ni le stock, ni la confirmation.

2. **Automatisation sécurisée du workflow médical (`src/predylics/prescriptions/`, `src/predylics/storage/`)** :
   - **Conception Zéro-IA / Zéro-LLM** : N'importe et n'appelle jamais aucun module d'IA, de LLM ou de reconnaissance vocale.
   - Résolution de l'identifiant vérifié de l'expéditeur WhatsApp par rapport aux patients enregistrés (numéros normalisés E.164 et identifiants cliniques distincts `patient_key`), effectuée avant toute récupération de média.
   - Validation PDF déterministe (`%PDF-1.x`/`2.x`, `%%EOF`, bornes de taille/pages, absence de chiffrement, blocage du JS/actions actifs, blocage des traversées de chemin sur les noms de fichiers, empreinte SHA-256, extraction déterministe de l'identifiant clinique du patient).
   - API authentifiée médecin (`/api/medical/*`) et CLI (`predylics.prescriptions.manage`) pour l'enregistrement des patients, la rotation des numéros, le téléversement des ordonnances (commençant toujours à l'état `pending`), l'autorisation du patient explicite, la révocation motivée, le remplacement de version (`superseded`), la rotation du numéro professionnel et la consultation du journal de traçabilité et des transmissions.
   - Stockage privé à clés opaques (`LocalPrivateStorage` implémenté et testé ; adaptateur `CloudObjectStorage` testé avec client simulé), revalidation avant transmission du document des 7 invariants sous verrou, prévention des doublons et sécurité d'état `UNKNOWN` avec réconciliation manuelle par le médecin.

## 3. Pile technologique

- **Backend :** Python 3.12, FastAPI, Uvicorn, Pydantic v2, `httpx`, `pypdf`, `cryptography`
- **Base de données :** PostgreSQL 17, SQLAlchemy 2.0 (asynchrone + `asyncpg`), Alembic (`0001`–`0005`)
- **Qualité et tests :** pytest, pytest-asyncio, Ruff
- **Conteneur et infrastructure :** Docker multi-étapes non-root (UID `10001`), Docker Compose, Terraform (`hashicorp/google ~> 6.0`), GitHub Actions

## 4. Décisions clés de sécurité

- Vérification HMAC-SHA256 en temps constant des webhooks (`X-Hub-Signature-256`) et validation du défi en temps constant ; `contacts[].profile.name` non vérifié ignoré.
- Séparation stricte entre l'IA/voix de l'assistant de commande et le workflow médical sans IA (vérifiée par tests AST et tests d'exécution).
- Déclencheurs PostgreSQL d'immuabilité sur `audit_events` (journal de traçabilité), `prescriptions`, `reports`, `quotes`, `registrations` et `authorizations`.
- Défense SSRF sur le téléchargement de médias (`https://` uniquement, redirections désactivées, liste blanche d'hôtes Meta) et zéro secret ou PDF dans les journaux ou les couches de l'image Docker de production.
- Aucune nouvelle tentative automatique sur les envois sortants ambigus (`TimeoutError` / 5xx -> `UNKNOWN`).

## 5. Résultats des tests automatisés, validations et répétition réelle

- **Tests unitaires (`pytest -q --ignore=tests/integration`)** : **190 réussis, 1 ignoré** (test de fumée en direct optionnel).
- **Tests d'intégration PostgreSQL 17** : **45 réussis** (suite complète : **235 réussis, 1 ignoré, 0 échec**).
- **Contrôles statiques et dépendances** : `ruff check .`, `ruff format --check .`, `pip check` — **RÉUSSI**.
- **Migrations** : `alembic upgrade head`, `alembic check` (zéro dérive), `alembic downgrade 0003`, `alembic upgrade head` — **RÉUSSI**.
- **Docker** : `docker compose config --quiet`, `docker compose --profile simulation config --quiet`, `docker build -t predylics:final-audit .` (UID `10001`, zéro `.pdf`/`.env`/paquet de dev) — **RÉUSSI**.
- **Terraform (`infra/`)** : `terraform fmt -check -recursive`, `init -backend=false`, `validate` — **RÉUSSI**.
- **Transcription vocale française locale (`faster-whisper`) :** Vérification de `faster-whisper==1.2.1` + `Systran/faster-whisper-base` (CPU int8) de bout en bout sur un véritable audio vocal français Ogg/Opus via `WhatsAppAudioTranscriber` -> FFmpeg -> `LocalSpeech.from_model` -> `interpret()` -> devis `STD` déterministe (`7 m²` -> `3 plaques`, `27,60 €`).
- **Répétition réelle sur bac à sable Meta WhatsApp Cloud API (anonymisée, jeux d'essai synthétiques uniquement) :**
  - **Exercice 1 (PIOLET) :** Webhook réel -> `7 m² STD` (`Devis 1`, 3 plaques, `27,60 €`) -> remplacement `5 HYD` (`Devis 1` invalidé, confirmation obsolète rejetée, `Devis 2`, 5 plaques, `74,00 €`) -> `Je valide le devis 2` -> `Votre commande est confirmée !` (`HYD : 12 -> 7`, `STD : 40`, l'ensemble des 7 réponses confirmées `delivered` via 21 webhooks de statut Meta).
  - **Exercice 2 (Workflow médical PDF) :** Un médecin authentifié a enregistré le patient synthétique `P01`, téléversé et accordé l'autorisation du patient pour `ordonnance-P01.pdf` via `/api/medical/*`. `bilan-P02.pdf` réel rejeté (`patient_identifier_mismatch`, 0 transmission du document) ; `bilan-P01.pdf` réel a déclenché l'envoi de `prescription.pdf` (`ordonnance-P01.pdf`) dans le même fil (`Delivery.status=SENT`, `Outbox.state=delivered`).

## 6. Démonstration locale et préparation de l'infrastructure

- Parcours locaux reproductibles (PIOLET, invalidation de devis, automatisation médicale P01/P02, prévention des doublons et gestion `UNKNOWN`, sécurité des webhooks) : [DEMO_GUIDE.md](DEMO_GUIDE.md).
- Correspondance exigences / code / tests : [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md).
- Le socle Terraform GCP (`infra/main.tf`) provisionne l'API Cloud Run v2 liée au compte de service à moindre privilège `google_service_account.runtime`, un bucket GCS privé versionné et les conteneurs Secret Manager (avec le worker complémentaire, Cloud SQL 17, le job de migration et l'observabilité documentés dans [DEPLOYMENT_GUIDE.md](../operations/DEPLOYMENT_GUIDE.md)).
- Workflows CI/CD GitHub Actions (`.github/workflows/ci.yml`, `deploy.yml`) : [CI_CD.md](../operations/CI_CD.md).

## 7. Limitations connues et statut des intégrations en conditions réelles

- **API Meta WhatsApp Cloud réelle :** **RÉPÉTÉ EN CONDITIONS RÉELLES (Bac à sable Meta — Texte et PDF)** — Vérifié de bout en bout pour l'assistant de commande texte PIOLET et la transmission du document PDF synthétique P01/P02 via de vrais webhooks Meta Graph API et appels sortants ; la suite automatisée pytest demeure simulée hors ligne (aucune note vocale mobile enregistrée via le transport Meta, bien que le pipeline vocal local `faster-whisper` Ogg/Opus vers devis soit vérifié).
- **IA NVIDIA / TokenRouter réelle :** **NON EXÉCUTÉ** lors de la répétition réelle ou des tests automatisés (vérifié via HTTP simulé et contrôle de configuration hors ligne `predylics.ai.check`).
- **Client SDK GCS concret (`GoogleCloudStorageClient`) :** Implémenté dans `src/predylics/storage/gcs.py` (extra optionnel `[gcs]`) et raccordé à `build_storage()` avec tests unitaires sur SDK simulé ; accès à un bucket GCP réel NON EXÉCUTÉ.
- **Déploiement GCP (`terraform apply`) :** **NON EXÉCUTÉ** (validation locale uniquement ; les versions initiales dans Secret Manager doivent être ajoutées hors bande avant que Cloud Run n'applique `version = "latest"`).
- **Exécution CI hébergée sur GitHub (`run 50868965118`) :** Bloquée par la limite de facturation/dépenses du compte GitHub pour les dépôts privés (les jobs n'ont pas démarré) ; toutes les commandes CI équivalentes ont réussi localement.
- **Conformité réglementaire :** Aucune conformité RGPD, HDS ou HIPAA n'est revendiquée ; jeux d'essai PDF fictifs synthétiques uniquement.
