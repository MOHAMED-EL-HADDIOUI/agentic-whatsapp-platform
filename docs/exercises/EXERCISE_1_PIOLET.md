# Exercice 1 — Assistant de commande WhatsApp PIOLET

Énoncé d’origine : [TEST TECHINIQUE.md](../../TEST%20TECHINIQUE.md) (`## Exercice 1`).

## 1. Périmètre métier et catalogue

Des chefs de chantier commandent des matériaux auprès de l’entreprise **PIOLET** au sein d’un unique fil WhatsApp, par messages texte ou vocaux en français, incluant les modifications en cours de conversation et la validation explicite de la commande.

Catalogue initial chargé via `python -m predylics.orders.seed` ([src/predylics/orders/seed.py](../../src/predylics/orders/seed.py)) :

| SKU | Produit | Surface / plaque | Prix unitaire | Stock initial |
| :---: | --- | :---: | :---: | :---: |
| `STD` | Standard | 3 m² | 9,20 € | 40 |
| `HYD` | Hydrofuge grand format | 3 m² | 14,80 € | 12 |
| `MINI` | Hydrofuge compacte | 1,5 m² | 8,90 € | 20 |

### Règles de calcul et distinctions obligatoires

| Message client | Règle déterministe | Devis généré et effet sur le stock |
| --- | --- | --- |
| *« Il me faut sept mètres carrés de plaques standard. »* | `ceil(7 / 3) = 3` plaques × `9,20 €` | **Devis 1 · 3 pièces STD · 27,60 €** — `0` stock réservé |
| *« J’ai besoin de cinq mètres carrés de plaques HYD. »* | `ceil(5 / 3) = 2` plaques × `14,80 €` | **2 pièces HYD · 29,60 €** — `0` stock réservé |
| *« Non, finalement cinq plaques hydrofuges grand format. »* | `5` plaques × `14,80 €` (nombre de plaques, pas des m²) | **Devis 2 • Remplace le devis 1 · 5 pièces HYD · 74,00 €** — Devis 1 marqué `superseded` ; `0` stock réservé |
| *« Je valide le devis 2 »* | Correspondance stricte `CONFIRM` + verrous `FOR UPDATE` | **« Votre commande est confirmée ! »** — stock `HYD` : `12 → 7` |
| *« Oui »* / *« Je valide le devis 1 »* / négation | Rejeté par la grammaire stricte et le contrôle de version | `0` stock réservé |

## 2. Matrice de traçabilité des exigences (Exercice 1)

| Exigence d’origine (`TEST TECHINIQUE.md`) | Modules dédiés Exercice 1 | Modules partagés de la plateforme | Tests automatisés | Statut observé et preuves |
| --- | --- | --- | --- | --- |
| Fil WhatsApp unique du premier message à la confirmation | `orders/models.py` (`Conversation`), `orders/service.py` (`respond`), `orders/handler.py` | `api/webhook.py`, `messaging/{ingress,processing,dispatch}.py`, `whatsapp/client.py` | `tests/integration/test_piolet.py`, `tests/integration/test_whatsapp_cloud.py` | **Implémenté et testé** (PostgreSQL 17 + répétition texte Meta Sandbox) |
| Numéro WhatsApp d’envoi configurable sans modifier le code | `orders/handler.py` | `config.py` (`WHATSAPP_PHONE_NUMBER_ID` / `ORDERS_PHONE_ID`), `whatsapp/client.py` | `tests/test_config.py`, `tests/whatsapp/test_cloud_client.py` | **Implémenté et testé** |
| Compréhension du français et gestion des ambiguïtés (`waterproof`, `conflict`, unité ou quantité manquante) | `orders/language.py`, `orders/interpretation.py`, `orders/service.py` (`clarification`) | `ai/{provider,chat,circuit,nvidia,tokenrouter,config}.py` | `tests/orders/test_language.py`, `tests/orders/test_interpretation.py`, `tests/ai/test_circuit_and_eval.py`, `tests/integration/test_piolet.py` | **Implémenté et testé** (hors ligne + LLM simulé + disjoncteur logiciel ; appels réels NVIDIA/TokenRouter non exécutés) |
| Commandes par notes vocales / audio (STT français) | `orders/interpretation.py` | `whatsapp/audio.py`, `ai/speech.py` (`LocalSpeech` + FFmpeg) | `tests/ai/test_speech.py`, `tests/orders/test_interpretation.py`, `tests/integration/test_whatsapp_cloud.py` | **Implémenté et vérifié localement** (`faster-whisper-base` Ogg/Opus vérifié localement ; note vocale téléphone en direct sur Meta non exécutée) |
| Consultation du catalogue, arrondi exact (`Decimal`) et totaux en centimes | `orders/seed.py`, `orders/models.py`, `orders/service.py` (`panels`, `euros`) | `db/session.py`, `migrations/0001,0003` | `tests/orders/test_language.py`, `tests/integration/test_orders.py`, `tests/integration/test_piolet.py` | **Implémenté et testé** (zéro calcul confié à l’IA) |
| Versionnement des devis et invalidation immédiate lors d’une modification (`Remplace le devis N`) | `orders/service.py:132–195`, `orders/models.py` (`uq_open_quote`) | `audit/models.py` | `tests/integration/test_orders.py`, `tests/integration/test_piolet.py` | **Implémenté et testé** |
| Validation du devis explicite et réservation du stock atomique PostgreSQL (`HYD : 12 → 7`) | `orders/language.py:52,87–95`, `orders/persistence.py` (`reserve_quote`) | `messaging/dispatch.py`, `orders/handler.py` (`current_order_reply`) | `tests/integration/test_orders.py` (`test_competing_confirmations`, `test_rollback_and_changed_price`), `tests/integration/test_piolet.py` | **Implémenté et testé** (verrous de ligne `FOR UPDATE` + rollback vérifié) |
| Démonstration WhatsApp réelle avec numéro configurable | `worker.py --transport whatsapp` | `whatsapp/client.py`, `api/webhook.py` | Répétition Meta Sandbox + Cloudflare Tunnel ; corroborée par reçus PG `wamid.*` | **Répété en direct (texte)** — capture anonymisée : [demo-piolet-whatsapp.png](../assets/demo-piolet-whatsapp.png) |

## 3. Modules partagés vs modules spécifiques

- **Spécifiques à l’Exercice 1 :** `src/predylics/orders/`, `src/predylics/ai/` (strictement isolés de l’Exercice 2 via `tests/test_architecture.py`).
- **Infrastructure partagée (réutilisée par les deux exercices) :** `src/main.py`, `src/predylics/api/{webhook,status,errors,dependencies}.py`, `src/predylics/db/`, `src/predylics/messaging/`, `src/predylics/whatsapp/`, `src/predylics/audit/`, `src/predylics/worker.py`.

## 4. Commandes de vérification et de démonstration

```powershell
# Tests unitaires Exercice 1 et évaluation IA (hors ligne)
pytest -q tests/orders/ tests/ai/

# Tests d'intégration PostgreSQL 17 Exercice 1 (nécessite une base jetable PREDYLICS_TEST_URL)
pytest -q tests/integration/test_orders.py tests/integration/test_piolet.py tests/integration/test_whatsapp_cloud.py

# Initialiser le catalogue et exécuter le worker en mode simulation hors ligne
python -m predylics.orders.seed
python -m predylics.worker --once
```

Consultez [DEMO_GUIDE.md](../submission/DEMO_GUIDE.md) pour le scénario complet pas à pas et [demo-piolet-whatsapp.png](../assets/demo-piolet-whatsapp.png) pour la capture anonymisée de la répétition Meta Sandbox.
