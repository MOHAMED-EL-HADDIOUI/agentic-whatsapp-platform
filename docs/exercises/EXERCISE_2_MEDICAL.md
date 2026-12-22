# Exercice 2 — Automatisation médicale et transmission sécurisée d’ordonnances

Énoncé d’origine : [TEST TECHINIQUE.md](../../TEST%20TECHINIQUE.md) (`## Exercice 2`).

## 1. Périmètre métier et garantie Zéro-IA

Un médecin dispose d’un numéro WhatsApp professionnel configurable et prépare des ordonnances au format PDF qu’il autorise explicitement pour chaque patient. Lorsqu’un patient inscrit envoie un résultat d’analyse PDF sur WhatsApp, la plateforme vérifie l’identité de l’expéditeur, valide le PDF, contrôle l’autorisation active du médecin et assure la transmission du document d’ordonnance correspondant dans la même conversation WhatsApp tout en assurant la prévention des doublons et des erreurs de destinataire.

**Garantie architecturale Zéro-IA :** le workflow médical n’importe, n’instancie et n’appelle jamais aucun LLM, agent IA, modèle d’embeddings ni moteur de reconnaissance vocale — garantie vérifiée statiquement sur tout le graphe d’imports transitifs par `tests/test_architecture.py::test_medical_workflow_has_zero_transitive_ai_imports` et dynamiquement par `tests/integration/test_medical_workflow.py::test_medical_pipeline_never_invokes_order_ai_providers`.

## 2. Matrice de traçabilité des exigences (Exercice 2)

| Exigence d’origine (`TEST TECHINIQUE.md`) | Modules dédiés Exercice 2 | Modules partagés de la plateforme | Tests automatisés | Statut observé et preuves |
| --- | --- | --- | --- | --- |
| 1. Recevoir un résultat d’analyse PDF sur WhatsApp | `prescriptions/handler.py` (`prepare_medical`, `LocalMediaFetcher`), `storage/pdf.py` | `api/webhook.py`, `whatsapp/client.py` (`WhatsAppPdfMediaFetcher`), `messaging/{ingress,processing}.py` | `tests/prescriptions/test_pdf_and_storage.py`, `tests/integration/test_medical_workflow.py`, `tests/integration/test_whatsapp_cloud.py` | **Implémenté et testé** (PostgreSQL 17 + répétition Meta Sandbox P01/P02) |
| 2. Identifier l’expéditeur WhatsApp de façon fiable | `prescriptions/identity.py`, `prescriptions/handler.py:118–138,209–289` | `messaging/envelopes.py` (`sender_key`), `api/webhook.py` (HMAC-SHA256) | `tests/prescriptions/test_identity.py`, `tests/integration/test_medical_workflow.py` (`test_unregistered_sender_never_fetches_media`) | **Implémenté et testé** (identité Meta vérifiée **avant** tout téléchargement de média ; le texte du PDF ne prouve jamais l’expéditeur) |
| 3. Retrouver l’ordonnance préalablement autorisée par le médecin | `prescriptions/service.py` (`upload_prescription`, `authorize_prescription`, `revoke_authorization`), `prescriptions/models.py` (`Authorization`) | `migrations/0001,0004` (déclencheur `guard_authorization_transition`) | `tests/integration/test_prescriptions.py`, `tests/integration/test_medical_workflow.py` (`test_authorization_states_pending_revoked_superseded_and_revoked_after_queue`) | **Implémenté et testé** (tout dépôt démarre à `pending` ; une révocation bloque même un envoi déjà mis en file) |
| 4. Assurer la transmission du document PDF au bon patient dans la même conversation | `prescriptions/dispatch.py` (`_revalidate_for_dispatch`, `dispatch_one_medical`) | `whatsapp/client.py` (`WhatsAppDocumentTransport`), `messaging/models.py` (`Outbox`) | `tests/integration/test_medical_workflow.py`, `tests/integration/test_whatsapp_cloud.py` | **Implémenté et testé** (revalidation sous verrou de 7 invariants avant envoi + contrôle SHA-256 à la lecture) |
| 5. Prévention des doublons et des erreurs de destinataire | `prescriptions/models.py` (`ReportReceipt`, `Delivery.idempotency_key`), `prescriptions/handler.py`, `prescriptions/dispatch.py` | `messaging/ingress.py` (`lock_key`, `reconcile`), `audit/models.py` | `tests/integration/test_medical_workflow.py` (`test_concurrent_duplicate_report_processing_delivers_once`, `test_database_enforces_unique_delivery_idempotency_key`, `test_provider_failure_retry_and_ambiguous_timeout_unknown_with_reconciliation`) | **Implémenté et testé** (unicité en base + état `UNKNOWN` sans nouvelle tentative aveugle + réconciliation manuelle) |
| Numéro WhatsApp du médecin configurable sans modifier le code source | `api/medical.py` (`PUT /config/contact-number`, `PUT /config/business-number`), `api/doctor_console.py`, `api/console/`, `prescriptions/service.py` | `migrations/0004,0005` (`medical_settings`), `config.py` | `tests/prescriptions/test_doctor_console.py`, `tests/integration/test_doctor_console_flow.py` | **Implémenté et testé** (séparation stricte : contact médecin E.164, Meta Business Phone Number ID, numéros patients E.164) |
| Ordonnances PDF configurables sans modifier le code source | `api/medical.py` (`POST /patients/{id}/prescriptions`), `api/console/`, `storage/{store,gcs,pdf,errors}.py`, `prescriptions/queries.py` | `Dockerfile` (`[gcs]`), `infra/main.tf` (bucket GCS privé versionné) | `tests/prescriptions/test_gcs_storage.py`, `tests/integration/test_doctor_console_flow.py`, `tests/integration/test_medical_workflow.py` | **Implémenté et testé** (stockage local privé `0o600` + `GoogleCloudStorageClient` vérifié en unitaire et conteneur ; bucket GCP réel non exécuté) |
| Jeux d’essai fictifs fournis (`P01`, `P02`) | `bilan-P01.pdf`, `ordonnance-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P02.pdf`, `prescriptions/seed.py` | `.dockerignore` (exclus de l’image Docker) | `tests/prescriptions/test_pdf_and_storage.py`, `tests/integration/test_prescriptions.py`, `tests/integration/test_medical_workflow.py` | **Implémenté et testé** (`P01→P01` et `P02→P02` ; croisement `P01↔P02` bloqué avec `0` envoi) |

## 3. Console médecin intégrée (`/doctor` — *Espace Médecin*)

Servie directement par FastAPI ([api/doctor_console.py](../../src/predylics/api/doctor_console.py), sans Node.js ni React) avec cookies chiffrés `HttpOnly; SameSite=Strict`, jeton `X-CSRF-Token` conservé uniquement en mémoire de fermeture JS, CSP stricte et 5 sections complètes :
- **Patients :** inscription des patients (`patient_key` + WhatsApp E.164), modification de numéro, révocation d’inscription.
- **Ordonnances :** téléversement PDF privé, empreinte SHA-256 et suivi des versions.
- **Autorisations :** approbation explicite (`pending → authorized`), révocation (`revoked`) et remplacement de version.
- **Configuration :** gestion distincte du numéro de contact médecin (E.164) et du Meta Business Phone Number ID (jetons fournisseur masqués côté serveur).
- **Historique & traçabilité :** suivi des transmissions, prévention des doublons, journal de traçabilité immuable et réconciliation manuelle des envois `UNKNOWN`.

## 4. Modules partagés vs modules spécifiques

- **Spécifiques à l’Exercice 2 :** `src/predylics/prescriptions/`, `src/predylics/storage/`, `src/predylics/api/{medical,doctor_console,doctor_session}.py`, `src/predylics/api/console/`.
- **Infrastructure partagée :** `src/main.py`, `src/predylics/api/{webhook,status,errors,dependencies}.py`, `src/predylics/db/`, `src/predylics/messaging/`, `src/predylics/whatsapp/`, `src/predylics/audit/`, `src/predylics/worker.py`.

## 5. Commandes de vérification et de démonstration

```powershell
# Tests unitaires Exercice 2 et isolation Zéro-IA (hors ligne)
pytest -q tests/prescriptions/ tests/test_architecture.py

# Tests d'intégration PostgreSQL 17 Exercice 2 (nécessite une base jetable PREDYLICS_TEST_URL)
pytest -q tests/integration/test_prescriptions.py tests/integration/test_medical_workflow.py tests/integration/test_doctor_console_flow.py

# Créer un compte médecin pour la console /doctor
python -m predylics.prescriptions.manage create-doctor --username dr.alice --display-name "Dr Alice"
```

Consultez [DEMO_GUIDE.md](../submission/DEMO_GUIDE.md) pour les scénarios locaux reproductibles et [demo-medical-whatsapp.png](../assets/demo-medical-whatsapp.png) pour la capture anonymisée de la répétition Meta Sandbox (`bilan-P01.pdf → prescription.pdf`, `bilan-P02.pdf → bloqué`).
