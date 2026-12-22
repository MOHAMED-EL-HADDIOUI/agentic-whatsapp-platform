# Predylics — Audit d'architecture d'ingénierie IA

## 1. Pipeline IA et parole de bout en bout (voie PIOLET uniquement)

```text
Webhook WhatsApp (texte / audio)
  → messaging/ingress.py (Inbox vérifié HMAC et scellé par Fernet)
  → worker.py (gestionnaire PIOLET UNIQUEMENT ; le gestionnaire médical reçoit provider=None, speech=None)
  → orders/interpretation.py:interpret()
      ├─ [audio] whatsapp/audio.py:WhatsAppAudioTranscriber -> ai/speech.py:decode() (FFmpeg pipe:0, <=30s)
      │          -> faster-whisper int8 STT français (no_speech_prob < 0.5, mean word prob >= 0.60)
      │          -> TranscriptionResult(text, source, confidence)
      ├─ Pré-filtre déterministe : len <= 500, blocage regex UNSAFE (termes injection/PII/médicaux/prix)
      ├─ orders/language.py:parse_order() (grammaire française déterministe pour STD/HYD/MINI, nombres, unités, confirmation/annulation)
      └─ [UNIQUEMENT si modification + quantité et unité connues + produit non résolu/hydrofuge + sans négation + descripteurs autorisés]
          -> Reconstruction d'un fragment minimal sans PII : "{amount} {unit} {whitelisted_descriptors}"
          -> ai/chat.py:ChatCompletions.extract() (CircuitBreaker + tentative HTTP unique + response_format=json_object)
          -> Pydantic strict Extraction(product: Literal['STD','HYD','MINI']|None, quantity: int|None, extra='forbid')
          -> Post-vérification déterministe : status==200, quantity == expected, concordance catégorie/descripteurs
  → orders/service.py:respond() (Decimal déterministe ceil(area/area_m2), prix en centimes entiers, Quote immuable)
  → orders/persistence.py:reserve_quote() (UNIQUEMENT sur message complet exact 'Je valide le devis <N>')
```

## 2. Abstraction des fournisseurs et gestion des pannes

| Contrôle | Implémentation | Vérification |
| --- | --- | --- |
| **Interface fournisseur** | Protocole `OrderProvider` (`src/predylics/ai/provider.py:24`) renvoyant `Result(status, latency_ms, model, usage, extraction)`. | `Nvidia` (`nvidia.py`) et `TokenRouter` (`tokenrouter.py`) partagent `ChatCompletions` (`chat.py`) sans modifier `orders/interpretation.py` ni `orders/service.py`. |
| **Sélection du fournisseur** | Drapeau explicite `--llm-provider` + `ai/config.py:configured_provider()`. Ne bascule jamais silencieusement d'un fournisseur à l'autre et ne mélange jamais les clés (`test_nvidia_never_uses_tokenrouter_key`). | Testé unitairement dans `tests/ai/test_nvidia.py` et `tests/ai/test_tokenrouter.py`. |
| **Épinglage de point de terminaison / SSRF** | Constantes HTTPS fixes (`integrate.api.nvidia.com`, `api.tokenrouter.com`) ; `Nvidia.from_settings` rejette toute `NVIDIA_BASE_URL` non approuvée ; `follow_redirects=False`, `trust_env=False`. | Testé unitairement (`test_untrusted_url_rejected`, `test_one_attempt_without_redirects`). |
| **Délais d'expiration et disjoncteur logiciel** | `asyncio.timeout(min(8, budget * 0.3))` par appel dans `interpret()`, `httpx.Timeout(60, connect=10)`, `retries=0`, plus `CircuitBreaker` (`src/predylics/ai/circuit.py`) câblé dans `ChatCompletions.extract()` (`closed -> open -> half_open`). | Testé unitairement (`tests/ai/test_circuit_and_eval.py::test_circuit_breaker_opens_fails_fast_and_recovers`, `test_provider_timeout_preserves_request_without_retry`). |
| **Dégradation gracieuse** | Toute défaillance LLM, ouverture du disjoncteur logiciel (`503`), expiration de délai, statut non-200 ou écart de schéma écarte silencieusement la sortie du modèle et retourne l'ébauche locale déterministe intacte (`parse_order`). | Testé unitairement (`test_disagreement_returns_unaltered_local_draft`). |

## 3. Sortie structurée, validation de schéma et résistance aux injections de prompt

1. **Schéma strict (`Extraction`, `ai/provider.py:9-12`) :** `ConfigDict(extra="forbid", strict=True)` rejette les clés supplémentaires (`{"confirm": true}`), les nombres sous forme de chaînes (`"5"`), les quantités négatives et les références hallucinées (`"OTHER"`). Seules les réponses avec `finish_reason == "stop"` sont analysées.
2. **Défense en trois couches contre les injections de prompt :**
   - **Liste noire pré-LLM (`UNSAFE`, `orders/interpretation.py:26-30`) :** Bloque avant tout appel fournisseur les messages contenant `ignore`, `instructions`, `prompt`, `system`, `developer`, `api`, `token`, `secret`, `password`, `ordonnance`, `patient`, `bilan`, `prix`, `remise`, `stock`, des URL, `@` ou `{}`.
   - **Minimisation / reconstruction de prompt (`interpretation.py:87-96`) :** Le message WhatsApp brut n'est **jamais** transmis au LLM. Seuls `{amount} {unit}` validés et des mots isolés issus de la liste blanche `DESCRIPTORS` de 43 mots sont envoyés — supprimant noms, numéros de téléphone, instructions libres et historique de fil.
   - **Frontière d'autorité post-LLM (`interpretation.py:103-137`) :** Le LLM ne peut **jamais** effectuer la validation du devis, annuler un devis, modifier quantités/prix/stock ni contourner la compatibilité déterministe des descripteurs (par exemple, renvoyer `HYD` pour `plaques classiques` est rejeté).

## 4. Pipeline de reconnaissance vocale (`ai/speech.py` et `whatsapp/audio.py`)

- **Validation du conteneur et de la taille :** Impose `whatsapp_audio_max_bytes` (par défaut `4 MiB`), une liste blanche MIME (`audio/ogg`, `audio/opus`, `audio/mpeg`, `audio/mp4`, `audio/aac`, `audio/amr`) et la vérification des octets magiques d'en-tête (`OggS` + `OpusHead`, `#!AMR`, `ftyp`).
- **Décodage FFmpeg cloisonné :** Lance `ffmpeg` avec `-protocol_whitelist pipe -i pipe:0` (zéro protocole système de fichiers ou réseau), un plafond strict `-t 31`, rejetant les notes `> 30 s` plutôt que de tronquer d'éventuelles négations ou corrections.
- **Inférence locale `faster-whisper` :** `local_files_only=True`, `device="cpu"`, `compute_type="int8"`, `language="fr"`, `condition_on_previous_text=False`, filtrage au niveau du mot (`no_speech_prob < 0.5`, probabilité moyenne par mot `>= 0.60`), garde `threading.Lock` non bloquante (`_busy`) contre les appels natifs concurrents.
- **Distinction du statut de vérification :**
  - **Vérifié localement :** Flux voix-vers-devis Ogg/Opus en français vérifié localement avec `Systran/faster-whisper-base` (`7 m² STD -> 3 panneaux, 27,60 €`) + tests unitaires dans `tests/ai/test_speech.py`.
  - **NON EXÉCUTÉ (UNVERIFIED) :** Capture réelle de note vocale sur téléphone WhatsApp via Meta Cloud API et précision d'inférence réelle des modèles NVIDIA/TokenRouter sur audio de chantier réel.

## 5. Méthodologie d'évaluation et frontières de confidentialité IA

- **Jeu d'évaluation déterministe (`tests/ai/test_circuit_and_eval.py`) :** Matrice déterministe de 12 cas couvrant la commande en français, `7 m² STD`, `5 panneaux HYD`, `5 m² HYD`, `MINI`, `hydrofuge` ambigu, `STD et HYD` contradictoire, validation du devis exacte vs simple `Oui`, annulation, rejet des panneaux fractionnaires, injection tarifaire et injection croisée médicale.
- **Aucune revendication de précision non mesurée :** Aucun pourcentage de précision LLM en direct ni de taux d'erreur de mots (WER) n'est revendiqué, les jeux de données audio réels sur téléphone et les appels NVIDIA/TokenRouter en direct n'ayant pas fait l'objet d'un benchmark.
- **Confidentialité et isolation du workflow médical :**
  - Aucun PDF patient, identifiant patient ou message médical n'atteint jamais `predylics.ai` (garanti par le test AST transitif `test_medical_workflow_has_zero_transitive_ai_imports` et le test d'exécution `test_medical_events_never_reach_either_provider`).
  - Les diagnostics et corps d'erreur fournisseurs sont écartés (`chat.py:102-104`) et l'absence de fuite des clés API dans les chaînes `model` renvoyées est vérifiée (`chat.py:88`).

## 6. Dette technique liée à l'IA

1. **Absence de banc d'évaluation de modèles en direct / jeu de référence (P2) :** Ajouter un exécuteur d'évaluation optionnel hors ligne / préproduction notant 50+ énoncés vocaux et textuels français bruités de chantier face à `Nvidia` et `TokenRouter` avant d'activer `--llm-provider` en production.
2. **État du disjoncteur logiciel par processus (P3) :** L'état de `CircuitBreaker` est local à chaque processus worker ; acceptable pour un pool pilote unique ou réduit, à réévaluer avec un état partagé si le parc atteint des dizaines de workers.
3. **Sérialisation mono-thread de la transcription native (`_busy` lock, P3) :** Les notes vocales concurrentes sur un même worker renvoient `None` (`unsupported`) si une inférence précédente est en cours ; monter en charge horizontalement ou isoler des workers STT si le trafic vocal concurrent augmente.
