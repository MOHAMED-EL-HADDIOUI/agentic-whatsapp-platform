# Predylics — Vue d'ensemble de l'architecture (cartographie en cinq couches)

## 1. Cartographie factuelle en cinq couches (vérifiée via les imports et l'AST)

| Couche | Emplacement(s) réel(s) du code | Responsabilités | Dépendances autorisées |
| --- | --- | --- | --- |
| **Couche 1 — Frontend** | `src/predylics/api/console/` (`index.html`, `styles.css`, `app.js`) | Interface web authentifiée du médecin (*Espace Médecin*) : 5 sections (`Patients`, `Ordonnances`, `Autorisations`, `Configuration`, `Historique & traçabilité`), jeton CSRF conservé en fermeture lexicale (*closure*), rendu DOM exclusivement via `textContent`. | Appels HTTP/JSON strictement vers `/api/medical/*` via `apiFetch()`. Aucun client DB, aucun `localStorage`, aucun secret serveur. |
| **Couche 2 — API et points d'entrée** | `src/main.py`, `src/predylics/api/` (`dependencies.py`, `medical.py`, `doctor_console.py`, `doctor_session.py`, `webhook.py`, `status.py`, `errors.py`)<br>**Points d'entrée non-HTTP :** `src/predylics/worker.py`, `src/predylics/orders/seed.py`, `src/predylics/prescriptions/manage.py`, `src/predylics/prescriptions/seed.py`, `src/predylics/whatsapp/smoke.py`, `src/predylics/ai/check.py` | Routage HTTP, vérification HMAC-SHA256 des webhooks, authentification médecin par Bearer/cookie + CSRF, validation de schémas Pydantic, middleware de corrélation `X-Request-ID`, traduction des exceptions, boucle d'interrogation du worker, CLI opérationnelles. | Services métier (Couche 3), requêtes de lecture (assistants de lecture Couche 4), `api.dependencies.get_session`, `db.health` (exception documentée de contrôle de santé). **Aucun `sqlalchemy.select` ni modèle ORM direct dans `predylics.api.*`.** |
| **Couche 3 — Services métier** | `src/predylics/orders/` (`service.py`, `handler.py`, `interpretation.py`, `language.py`)<br>`src/predylics/prescriptions/` (`service.py`, `handler.py`, `dispatch.py`, `auth.py`, `identity.py`)<br>`src/predylics/messaging/` (`processing.py`, `dispatch.py`, `envelopes.py`) | Invariants métier et cas d'usage : analyse linguistique française, calcul de panneaux en `Decimal`, cycle de vie des devis, orchestration atomique de la réservation du stock, cycle de vie patient/médecin/ordonnance, revalidation en 7 points avant transmission du document, automates d'états inbox/outbox transactionnels. | Modules d'accès aux données, `models.py` (dans la frontière de persistance du domaine), ports d'infrastructure (`OrderProvider`, `DocumentStorage`, `Transport`, `DocumentTransport`, `MediaFetcher`). **Aucun import `fastapi`/`starlette`.** |
| **Couche 4 — Accès aux données et adaptateurs** | **Persistance :** `src/predylics/db/` (`base.py`, `record.py`, `session.py`, `health.py`), `src/predylics/orders/persistence.py`, `src/predylics/prescriptions/persistence.py`, `src/predylics/prescriptions/queries.py`, `src/predylics/messaging/ingress.py`, `*/models.py`<br>**Adaptateurs externes :** `src/predylics/storage/` (`errors.py`, `store.py`, `gcs.py`, `pdf.py`), `src/predylics/whatsapp/` (`client.py`, `audio.py`, `events.py`, `status.py`), `src/predylics/ai/` (`provider.py`, `chat.py`, `circuit.py`, `nvidia.py`, `tokenrouter.py`, `config.py`, `speech.py`) | Cycle de vie moteur et pool, écritures atomiques verrouillées par ligne, lectures bornées en requête unique (zéro N+1), stockage PDF privé à clé opaque (local et SDK GCS), adaptateur HTTP Meta Graph API v22.0, adaptateurs LLM et `faster-whisper`. | Moteur/sessions asynchrones SQLAlchemy, `asyncpg`, `httpx`, `pypdf`, `google-cloud-storage`, `faster-whisper`. **Aucun import `fastapi`/`starlette` ; aucun import circulaire.** |
| **Couche 5 — Base de données** | PostgreSQL 17 + `migrations/env.py` + `migrations/versions/0001`–`0005` | 15 tables relationnelles, clés étrangères composites, index uniques partiels, contraintes `CHECK`, colonne calculée `total_cents`, déclencheurs PL/pgSQL d'immuabilité et de transition (`reject_snapshot_change`, `guard_authorization_transition`). | Aucune (couche de persistance terminale). |

> **Note sur les canaux :** Meta WhatsApp est un **canal de messagerie externe**, et non un module frontend applicatif ; les webhooks entrants arrivent en Couche 2 (`api/webhook.py`), tandis que `src/predylics/api/console/` constitue le véritable frontend applicatif de Couche 1.

## 2. Diagramme de l'architecture en cinq couches et exceptions approuvées

```mermaid
flowchart TB
    subgraph L1["Couche 1 : Frontend (/doctor)"]
        UI["console/index.html + app.js + styles.css"]
    end

    WA["Canal externe : Meta WhatsApp Cloud API"]

    subgraph L2["Couche 2 : API et points d'entrée non-HTTP"]
        APP["src/main.py (FastAPI + X-Request-ID)"]
        API_MED["api/medical.py + doctor_console.py + doctor_session.py"]
        API_WH["api/webhook.py (HMAC-SHA256)"]
        API_ST["api/status.py (/health, /ready)"]
        WORKER["worker.py (Boucle d'interrogation durable)"]
        CLI["CLI (orders.seed, prescriptions.manage/seed)"]
    end

    subgraph L3["Couche 3 : Services métier (sans framework)"]
        ORD_SVC["orders/ (service, handler, interpretation, language)"]
        MED_SVC["prescriptions/ (service, handler, dispatch, auth, identity)"]
        MSG_SVC["messaging/ (processing, dispatch, envelopes)"]
    end

    subgraph L4["Couche 4 : Accès aux données et adaptateurs externes"]
        DAL["Accès données (db/session, orders/persistence, prescriptions/persistence & queries, messaging/ingress)"]
        HEALTH["db/health.py (Exception /ready approuvée)"]
        STORAGE["storage/ (store, gcs, pdf, errors)"]
        WA_CLIENT["whatsapp/ (client, audio, events)"]
        AI_ADAPT["ai/ (provider, chat, circuit, nvidia, tokenrouter, speech)"]
    end

    subgraph L5["Couche 5 : Base de données et coffre-fort privé"]
        PG[("PostgreSQL 17\nAlembic 0001-0005\nDéclencheurs et verrous")]
        VAULT[("Coffre-fort PDF privé\nLocal 0600 / GCS privé")]
    end

    UI -->|"HTTPS + Cookie HttpOnly + X-CSRF-Token"| API_MED
    WA -->|"Webhook HTTPS + HMAC-SHA256"| API_WH
    APP --> API_MED & API_WH & API_ST

    API_MED --> MED_SVC
    API_MED -->|"Requêtes de lecture bornées"| DAL
    API_WH --> DAL
    API_ST -.->|"Exception documentée"| HEALTH
    WORKER --> MSG_SVC & ORD_SVC & MED_SVC
    CLI --> ORD_SVC & MED_SVC

    ORD_SVC --> DAL
    ORD_SVC -->|"Optionnel PIOLET uniquement"| AI_ADAPT
    MED_SVC --> DAL
    MED_SVC --> STORAGE
    MSG_SVC --> DAL
    WORKER --> WA_CLIENT

    DAL --> PG
    HEALTH --> PG
    STORAGE --> VAULT
```

## 3. Flux de requêtes de bout en bout

### Flux 1 — Action authentifiée du médecin (Couche 1 → Couche 5)
1. **Couche 1 (`console/app.js`) :** Le médecin clique sur *« Autoriser »* → `apiFetch("/api/medical/authorizations/{id}/authorize", { method: "POST", headers: { "X-CSRF-Token": csrfToken } })`.
2. **Couche 2 (`api/medical.py:authorize_prescription_endpoint`) :** `require_doctor` valide le cookie Fernet chiffré via `doctor_session.decode_session_cookie_value()`, vérifie l'existence en direct d'un `Doctor` non révoqué via `prescriptions.auth.get_active_doctor_by_id()`, puis contrôle l'origine identique et le jeton CSRF en temps constant.
3. **Couche 3 (`prescriptions/service.py:authorize_prescription`) :** Acquiert un verrou `FOR UPDATE` sur `Authorization` (ainsi que sur toute autorisation du patient concurrente active), vérifie `status == 'pending'`, remplace le cas échéant l'autorisation active antérieure, définit `status='authorized'`, `approved_by`, `authorized_at` et ajoute un événement `AuditEvent` au journal de traçabilité.
4. **Couche 5 (PostgreSQL 17) :** Applique `uq_active_patient_grant`, `ck_authorizations_approved_actor` et le déclencheur `guard_authorization_state` lors de la validation de la transaction.

### Flux 2 — Validation du devis et commande WhatsApp PIOLET (Webhook → Worker → Outbox)
1. **Couche 2 (`api/webhook.py:receive`) :** Valide `X-Hub-Signature-256` (en temps constant) et le plafond de `1 MiB` → normalise `Incoming` → appelle `messaging/ingress.py:persist_batch` (verrou consultatif de fil + `ON CONFLICT DO NOTHING` sur `(business_id, provider_message_id)` + charge utile scellée par Fernet) → renvoie HTTP `200`.
2. **Couche 3 (`messaging/processing.py:process_one` → `orders/handler.py:prepare_order`) :** Prend en charge l'élément inbox le plus ancien non bloqué via `FOR UPDATE SKIP LOCKED` + jeton de bail → interprète hors transaction (`orders/interpretation.py`) → valide `orders/service.py:respond` → `orders/persistence.py:reserve_quote` (`FOR UPDATE` sur `Conversation`, `Quote`, `Product.price_cents`, `Inventory.available >= quantity` conditionnel, insertion de `Order`, `Reservation`, `Outbox`, `AuditEvent`).
3. **Couche 3/4 (`messaging/dispatch.py:dispatch_one` → `whatsapp/client.py:WhatsAppTextTransport`) :** Prend en charge l'outbox en attente → revérifie `current_order_reply()` → envoie via Meta Graph API → enregistre `provider_message_id` ou `unknown` en cas de délai expiré → réconcilie de manière monotone les webhooks d'accusé de statut.

### Flux 3 — Transmission du document PDF médical zéro-IA (Webhook → Worker → Coffre-fort privé)
1. **Couche 2 (`api/webhook.py:receive`) :** Vérifie la signature, contrôle la configuration `MedicalConfig` active ayant fait l'objet d'une rotation en DB via `prescriptions/queries.py:get_active_configured_business_id()` si nécessaire, puis persiste un `Inbox(workflow='prescriptions')` scellé.
2. **Couche 3 (`prescriptions/handler.py:prepare_medical`) :** Vérifie une `Registration` active par clé d'expéditeur vérifiée **avant** de télécharger le média → récupère le PDF via `MediaFetcher` → valide `%PDF`/`%%EOF`/taille/pages/contenu actif/SHA-256/identifiant clinique unique (`storage/pdf.py`) → stocke de façon privée → sous `FOR UPDATE` + verrou consultatif sur l'empreinte vérifie `extracted_id == patient.patient_key`, assure la prévention des doublons (`ReportReceipt`), localise l'`Authorization` active, crée `Outbox` + `Delivery(status='PENDING')`.
3. **Couche 3/4 (`prescriptions/dispatch.py:dispatch_one_medical`) :** Verrouille et revalide les 7 invariants (`_revalidate_for_dispatch`), contrôle les octets stockés par rapport au SHA-256 persisté (`storage.read_verified`), envoie via `WhatsAppDocumentTransport` et enregistre `SENT`, `FAILED` ou `UNKNOWN` (zéro nouvelle tentative aveugle).

## 4. Matrice de propriété des données

| Domaine | Tables détenues | Propriétaire(s) en écriture | Propriétaire(s) en lecture |
| --- | --- | --- | --- |
| **Colonne vertébrale de messagerie** | `inbox`, `outbox`, `status_receipts` | `messaging/ingress.py`, `messaging/processing.py`, `messaging/dispatch.py`, `orders/persistence.py`, `prescriptions/handler.py`, `prescriptions/dispatch.py` | Idem + `orders/service.py` (vérification de `Outbox.state` avant confirmation) |
| **Commerce PIOLET** | `products`, `inventory`, `conversations`, `quotes`, `orders`, `reservations` | `orders/seed.py`, `orders/service.py`, `orders/persistence.py` | `orders/service.py`, `orders/handler.py`, `orders/persistence.py` |
| **Coffre-fort médical** | `doctors`, `medical_settings`, `patients`, `registrations`, `reports`, `prescriptions`, `authorizations`, `report_receipts`, `deliveries` | `prescriptions/auth.py`, `prescriptions/service.py`, `prescriptions/handler.py`, `prescriptions/persistence.py`, `prescriptions/dispatch.py`, `messaging/ingress.py` (réconciliation des accusés de statut sur `Delivery`) | `prescriptions/queries.py`, `prescriptions/service.py`, `prescriptions/handler.py`, `prescriptions/dispatch.py` |
| **Journal de traçabilité** | `audit_events` (ajout seul ; un déclencheur DB interdit `UPDATE`/`DELETE`) | Tous les services métier et le worker de messagerie | `prescriptions/queries.py:list_audit_records` |
