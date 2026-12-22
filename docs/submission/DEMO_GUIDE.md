# Guide de démonstration locale déterministe

**Projet :** Predylics — Plateforme WhatsApp Agentique

Toutes les commandes ci-dessous reposent sur des suites de tests vérifiées, de véritables transactions PostgreSQL 17, des webhooks WhatsApp signés et des fournisseurs externes simulés ou enregistreurs. Aucun message WhatsApp réel ni aucune requête IA externe ne sont envoyés.

## Prérequis (Windows PowerShell)

1. Activer l'environnement virtuel contenant les dépendances de développement installées :

```powershell
.\.venv\Scripts\Activate.ps1
```

2. Faire pointer `PREDYLICS_TEST_URL` vers une base de données PostgreSQL 17 jetable (chaque test crée, migre et supprime automatiquement un schéma isolé) :

```powershell
$env:PREDYLICS_TEST_URL = "postgresql+asyncpg://predylics:<password>@127.0.0.1:5432/predylics_test"
```

---

## Démonstration A — Assistant de commande PIOLET (7 m² STD = 3 plaques = 27,60 € et confirmation atomique)

Exerce l'intégralité du flux webhook signé -> boîte de réception (`inbox`) -> worker -> tarification déterministe -> boîte d'envoi (`outbox`) -> API Graph simulée, incluant :
- Demande de **7 m² STD** -> `3 plaques`, **27,60 €** (`27,60 €`) avec aucune réservation du stock avant confirmation.
- Demande de **5 m² HYD** par message vocal + extraction LLM -> `2 plaques`, **29,60 €** (`29,60 €`), invalidant le Devis 1.
- Validation du devis via `"Je valide le devis 2"` -> décrémentation atomique du stock (`HYD : 12 -> 10`, `STD` inchangé à `40`), réponse `"Votre commande est confirmée !"` et progression du statut de transmission du document/message (`accepted -> sent -> delivered -> read`).

```powershell
pytest -v tests/integration/test_whatsapp_cloud.py -k "test_piolet_cloud_text_voice_llm_scenarios_and_status_webhooks"
```

Pour vérifier également le parcours de remplacement exact du cahier des charges initial (**5 plaques HYD = 74,00 €**, `HYD : 12 -> 7`, `STD : 40`) :

```powershell
pytest -v tests/integration/test_piolet.py -k "test_reference_journey_and_duplicate_confirmations"
```

---

## Démonstration B — Invalidation de devis et annulation

Vérifie que :
- La modification du produit ou de la quantité marque immédiatement le devis précédent comme `superseded`.
- Les confirmations obsolètes (`"Je valide le devis 1"`), un simple `"Oui"`, les négations et les messages issus d'un autre fil de discussion ne déclenchent jamais de réservation du stock.
- Les devis remplacés encore en file d'attente sont écartés avant l'envoi.
- `"Annuler"` clôture l'offre en cours sans procéder à une réservation du stock.

```powershell
pytest -v tests/integration/test_piolet.py -k "test_clarifications_and_cancellation or test_superseded_queued_quote_is_never_sent"
```

---

## Démonstration C — Automatisation du workflow médical (Jeux d'essai synthétiques P01 et P02)

Vérifie l'intégralité du workflow médical sans IA à l'aide des quatre jeux d'essai synthétiques fournis (`bilan-P01.pdf`, `ordonnance-P01.pdf`, `bilan-P02.pdf`, `ordonnance-P02.pdf`) :
- Enregistrement des patients synthétiques `P01` et `P02` avec des numéros WhatsApp normalisés au format E.164.
- Téléversement des ordonnances (toujours créées à l'état `pending`, jamais autorisées automatiquement) et autorisation du patient explicitement accordée par un médecin authentifié.
- Traitement de `bilan-P01.pdf` -> transmission du document `ordonnance-P01.pdf` uniquement à `P01`.
- Tentatives croisées entre patients (`P01` envoyant `bilan-P02.pdf`, `P02` envoyant `bilan-P01.pdf`, expéditeur non enregistré) -> rejetées avec zéro transmission du document.
- Révocation de l'autorisation du patient après la mise en file d'attente d'une transmission -> la revalidation préalable à l'envoi bloque l'expédition (`FAILED` / `authorization_revoked`).

```powershell
pytest -v tests/integration/test_medical_workflow.py -k "test_fixture_pairs_p01_and_p02_end_to_end_and_cross_patient_rejection or test_authorization_states_pending_revoked_superseded_and_revoked_after_queue or test_doctor_management_api_lifecycle_duplicate_pdf_and_privacy"
```

Amorçage local facultatif de la base de données pour une inspection manuelle de l'API sur une base jetable (après `alembic upgrade head`) :

```powershell
# Créer un compte médecin et afficher son jeton bearer à usage unique
python -m predylics.prescriptions.manage create-doctor --username dr.demo --display-name "Dr Demo"

# Injecter les jeux d'essai synthétiques P01/P02 (omettre --authorize pour laisser les ordonnances à l'état pending)
python -m predylics.prescriptions.seed --fixtures-dir . --authorize
```

---

## Démonstration D — Prévention des doublons et gestion des transmissions incertaines (`UNKNOWN`)

Vérifie que :
- Le traitement concurrent de doublons de bilans identiques produit exactement un `ReportReceipt` et une seule `Delivery`.
- Les erreurs de limitation de débit `429` / les échecs `NotSent` survenus avant l'envoi déclenchent une nouvelle tentative avec délai exponentiel jusqu'à `worker_max_attempts` avant de passer à `FAILED`.
- Les exceptions ambiguës `TimeoutError` / `ReadTimeout` font basculer `Delivery.status` vers `UNKNOWN` (`Outbox.state = 'unknown'`) avec **zéro nouvelle tentative aveugle**, puis se résolvent proprement via une réconciliation manuelle explicite du médecin.

```powershell
pytest -v tests/integration/test_medical_workflow.py -k "test_concurrent_duplicate_report_processing_delivers_once or test_provider_failure_retry_and_ambiguous_timeout_unknown_with_reconciliation"
pytest -v tests/integration/test_whatsapp_cloud.py -k "test_cloud_rate_limit_retry_and_timeout_unknown_no_blind_retry"
```

---

## Démonstration E — Sécurité des webhooks et protection contre le rejeu

Vérifie :
- La vérification du défi `GET /webhooks/whatsapp` (200 sur jeton valide, 403 sur jeton invalide).
- La vérification HMAC-SHA256 en temps constant sur `POST /webhooks/whatsapp` (200 sur signature valide, 403 sur signature absente ou altérée, 400 sur JSON malformé, 413 sur corps trop volumineux).
- La prévention des doublons idempotente des identifiants de messages fournisseur dans la table PostgreSQL `inbox`.

```powershell
pytest -v tests/test_webhook.py
pytest -v tests/integration/test_pipeline.py -k "test_signed_batch_to_recording_transport"
```

---

## Synthèse de la validation hors ligne (sans base de données)

Pour exécuter tous les tests unitaires indépendants de la base de données (signatures de webhook, normalisation E.164, vérification SHA-256 des jeux d'essai PDF, intégrité du stockage privé, classification des erreurs de l'API Graph WhatsApp et isolation sans IA du workflow médical) :

```powershell
pytest -q --ignore=tests/integration
```

Penser à supprimer la variable `PREDYLICS_TEST_URL` une fois les tests terminés :

```powershell
Remove-Item Env:PREDYLICS_TEST_URL -ErrorAction SilentlyContinue
```

---

## Preuves vérifiées du bac à sable Meta WhatsApp en conditions réelles (anonymisées)

Capturées lors d'une répétition locale de bout en bout via le bac à sable Meta WhatsApp Cloud API (`+1 (555) 201-6486`) avec Cloudflare Tunnel, PostgreSQL 17 et uniquement des jeux d'essai synthétiques (`SIMULATION • SANS VALEUR MÉDICALE`). Les numéros personnels, contacts et jetons sont exclus.

### Exercice 1 — Assistant de commande PIOLET (`7 m² STD` -> remplacement `5 HYD` -> validation du devis explicite)

![Bac à sable Meta WhatsApp en conditions réelles — Assistant de commande PIOLET](../assets/demo-piolet-whatsapp.png)

### Exercice 2 — Automatisation PDF du workflow médical (`bilan-P01.pdf` -> `prescription.pdf`, `bilan-P02.pdf` bloqué)

![Bac à sable Meta WhatsApp en conditions réelles — Automatisation PDF médicale](../assets/demo-medical-whatsapp.png)
