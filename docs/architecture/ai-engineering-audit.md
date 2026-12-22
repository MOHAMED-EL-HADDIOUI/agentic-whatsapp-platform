# Predylics — AI Engineering Architecture Audit

## 1. End-to-End AI & Speech Pipeline (PIOLET Lane Only)

```text
WhatsApp Webhook (text / audio)
  → messaging/ingress.py (HMAC-verified, Fernet-sealed Inbox)
  → worker.py (PIOLET handler ONLY; medical handler receives provider=None, speech=None)
  → orders/interpretation.py:interpret()
      ├─ [audio] whatsapp/audio.py:WhatsAppAudioTranscriber -> ai/speech.py:decode() (FFmpeg pipe:0, <=30s)
      │          -> faster-whisper int8 French STT (no_speech_prob < 0.5, mean word prob >= 0.60)
      │          -> TranscriptionResult(text, source, confidence)
      ├─ Deterministic pre-filter: len <= 500, UNSAFE regex block (injection/PII/medical/pricing terms)
      ├─ orders/language.py:parse_order() (deterministic French grammar for STD/HYD/MINI, numbers, units, confirm/cancel)
      └─ [ONLY if edit + quantity & unit known + product unresolved/waterproof + no negation + whitelisted descriptors]
          -> Reconstruct minimal non-PII fragment: "{amount} {unit} {whitelisted_descriptors}"
          -> ai/chat.py:ChatCompletions.extract() (CircuitBreaker + single HTTP attempt + response_format=json_object)
          -> Pydantic strict Extraction(product: Literal['STD','HYD','MINI']|None, quantity: int|None, extra='forbid')
          -> Deterministic post-verification: status==200, quantity == expected, descriptor-category agreement
  → orders/service.py:respond() (deterministic Decimal ceil(area/area_m2), integer-cent pricing, immutable Quote)
  → orders/persistence.py:reserve_quote() (ONLY on exact whole-message 'Je valide le devis <N>')
```

## 2. Provider Abstraction & Failure Handling

| Control | Implementation | Verification |
| --- | --- | --- |
| **Provider Interface** | `OrderProvider` Protocol (`src/predylics/ai/provider.py:24`) returning `Result(status, latency_ms, model, usage, extraction)`. | `Nvidia` (`nvidia.py`) and `TokenRouter` (`tokenrouter.py`) share `ChatCompletions` (`chat.py`) without altering `orders/interpretation.py` or `orders/service.py`. |
| **Provider Selection** | Explicit `--llm-provider` flag + `ai/config.py:configured_provider()`. Never silently falls back across providers or mixes keys (`test_nvidia_never_uses_tokenrouter_key`). | Unit tested in `tests/ai/test_nvidia.py` & `tests/ai/test_tokenrouter.py`. |
| **Endpoint Pinning / SSRF** | Fixed HTTPS constants (`integrate.api.nvidia.com`, `api.tokenrouter.com`); `Nvidia.from_settings` rejects untrusted `NVIDIA_BASE_URL`; `follow_redirects=False`, `trust_env=False`. | Unit tested (`test_untrusted_url_rejected`, `test_one_attempt_without_redirects`). |
| **Timeouts & Circuit Breaker** | Per-call `asyncio.timeout(min(8, budget * 0.3))` in `interpret()`, `httpx.Timeout(60, connect=10)`, `retries=0`, plus `CircuitBreaker` (`src/predylics/ai/circuit.py`) wired into `ChatCompletions.extract()` (`closed -> open -> half_open`). | Unit tested (`tests/ai/test_circuit_and_eval.py::test_circuit_breaker_opens_fails_fast_and_recovers`, `test_provider_timeout_preserves_request_without_retry`). |
| **Graceful Degradation** | Any LLM failure, circuit open (`503`), timeout, non-200 status, or schema mismatch silently discards model output and returns the unaltered deterministic local draft (`parse_order`). | Unit tested (`test_disagreement_returns_unaltered_local_draft`). |

## 3. Structured Output, Schema Validation & Prompt-Injection Resistance

1. **Strict Schema (`Extraction`, `ai/provider.py:9-12`):** `ConfigDict(extra="forbid", strict=True)` rejects extra keys (`{"confirm": true}`), stringified numbers (`"5"`), negative quantities, and hallucinated SKUs (`"OTHER"`). Only `finish_reason == "stop"` is parsed.
2. **Three-Layer Prompt-Injection Defense:**
   - **Pre-LLM Blocklist (`UNSAFE`, `orders/interpretation.py:26-30`):** Blocks messages containing `ignore`, `instructions`, `prompt`, `system`, `developer`, `api`, `token`, `secret`, `password`, `ordonnance`, `patient`, `bilan`, `prix`, `remise`, `stock`, URLs, `@`, `{}` before any provider call.
   - **Prompt Minimization / Reconstruction (`interpretation.py:87-96`):** The raw WhatsApp message is **never** forwarded to the LLM. Only validated `{amount} {unit}` plus single words present in the 43-word `DESCRIPTORS` allowlist are sent — stripping names, phone numbers, free-form instructions, and thread history.
   - **Post-LLM Authority Boundary (`interpretation.py:103-137`):** The LLM can **never** confirm/cancel quotes, alter quantities/prices/inventory, or override deterministic descriptor compatibility (e.g., returning `HYD` for `plaques classiques` is rejected).

## 4. Speech-to-Text Pipeline (`ai/speech.py` & `whatsapp/audio.py`)

- **Container & Size Validation:** Enforces `whatsapp_audio_max_bytes` (default `4 MiB`), MIME allowlist (`audio/ogg`, `audio/opus`, `audio/mpeg`, `audio/mp4`, `audio/aac`, `audio/amr`), and magic-byte header verification (`OggS` + `OpusHead`, `#!AMR`, `ftyp`).
- **Sandboxed FFmpeg Decoding:** Spawns `ffmpeg` with `-protocol_whitelist pipe -i pipe:0` (zero filesystem/network protocols), `-t 31` hard cap, rejecting notes `> 30 s` rather than truncating negations or corrections.
- **Local `faster-whisper` Inference:** `local_files_only=True`, `device="cpu"`, `compute_type="int8"`, `language="fr"`, `condition_on_previous_text=False`, word-level gating (`no_speech_prob < 0.5`, mean word probability `>= 0.60`), non-blocking `threading.Lock` guard (`_busy`) against overlapping native calls.
- **Verification Status Distinction:**
  - **Locally verified:** French Ogg/Opus voice-to-quote flow verified locally with `Systran/faster-whisper-base` (`7 m² STD -> 3 panels, 27,60 €`) + unit tests in `tests/ai/test_speech.py`.
  - **NOT RUN (UNVERIFIED):** Live WhatsApp handset voice-note capture over Meta Cloud API and live NVIDIA/TokenRouter model inference accuracy on real field audio.

## 5. Evaluation Methodology & AI Privacy Boundaries

- **Deterministic Evaluation Fixture (`tests/ai/test_circuit_and_eval.py`):** 12-case deterministic matrix covering French ordering, `7 m² STD`, `5 HYD panels`, `5 m² HYD`, `MINI`, ambiguous `hydrofuge`, conflicting `STD et HYD`, exact confirmation vs. bare `Oui`, cancellation, fractional panel rejection, pricing injection, and medical-crossover injection.
- **No Unmeasured Accuracy Claims:** No live LLM accuracy or Word Error Rate (WER) percentage is claimed because live NVIDIA/TokenRouter and real handset audio datasets have not been benchmarked.
- **Privacy & Medical Isolation:**
  - Zero patient PDFs, patient identifiers, or medical messages ever touch `predylics.ai` (enforced by transitive AST test `test_medical_workflow_has_zero_transitive_ai_imports` and runtime test `test_medical_events_never_reach_either_provider`).
  - Provider diagnostics/error bodies are discarded (`chat.py:102-104`) and API keys are checked against returned `model` strings (`chat.py:88`).

## 6. AI-Related Technical Debt

1. **No Live Model Eval Harness / Benchmark Dataset (P2):** Add an opt-in offline/staging evaluation runner scoring 50+ noisy French construction voice/text utterances against `Nvidia` and `TokenRouter` before enabling `--llm-provider` in production.
2. **Per-Process Circuit Breaker State (P3):** `CircuitBreaker` state is local to each worker process; acceptable for pilot single/small worker pools, revisit with shared state if scaling to dozens of workers.
3. **Single-Thread Native STT Serialization (`_busy` lock, P3):** Concurrent voice notes on one worker return `None` (`unsupported`) if a prior inference is active; scale horizontally or isolate STT workers if concurrent voice traffic increases.
