# Vidéo et présentation technique — Rapport historique (version anglaise initiale)

> [!NOTE]
> **Archive historique :** rapport de la première livraison anglophone (`commit 487d926`). Les résultats actuels en français figurent dans [demo/DEMO-REPORT.md](../../demo/DEMO-REPORT.md), [VIDEO_AUDIT_FR_V2.md](VIDEO_AUDIT_FR_V2.md), [DEMONSTRATION_CONSISTENCY_AUDIT.md](DEMONSTRATION_CONSISTENCY_AUDIT.md), [FRENCH_PRESENTATION_AUDIT.md](FRENCH_PRESENTATION_AUDIT.md) et [FRENCH_LOCALIZATION_REPORT.md](FRENCH_LOCALIZATION_REPORT.md).

- **Projet :** Predylics — Plateforme WhatsApp Agentique
- **Dépôt :** `https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform` (`main`, commit vérifié `487d926ce3f6a387dcec35ec8c819068404d7b62`)
- **Périmètre de l'audit :** Revue créative et technique des fichiers d'origine `predylics-whatsapp-demo.mp4` et `Predylics_Technical_Presentation.pptx`, production des versions améliorées `predylics-technical-demo-final.mp4` et `Predylics_Technical_Presentation_Final.pptx`, et vérification de cohérence de bout en bout par rapport à la vérité du dépôt.
- **Fichiers sources d'origine :** **Préservés à 100 % intacts** (vérifiés par comparaison d'empreintes SHA-256).

---

## A. Synthèse de l'audit et de l'amélioration de la vidéo

- **Fichier original audité :** `predylics-whatsapp-demo.mp4` (`3,272,105` octets, `65,67 s`, `1280×912` `80:57`, `30 fps`, H.264 High, muet, SHA-256 `78C1968A2E818FC3752022187F65211F1C31623CE2A6B0CE36DA778F6866F214`).
- **Problèmes initiaux identifiés (`docs/VIDEO_AUDIT.md`) :**
  - Résolution non standard `1280×912` (`80:57`) au lieu du `16:9` HD.
  - Badge de clôture obsolète (`226 Automated Tests Passing`) au lieu du commit `487d926` (`235 passed, 1 skipped`).
  - Sept pauses figées (jusqu'à `7,8 s` sur `bilan-P01.pdf` et `8,2 s` sur `bilan-P02.pdf`) et un carton intermédiaire trop sombre à `t=37 s`.
  - Aucune présentation du code source, aucune capture de la console web `/doctor`, aucune distinction explicite `5 m² HYD -> 2 plaques -> 29,60 €` et aucun encart explicite `"Zero LLM"` pour le workflow médical.
- **Vérification d'authenticité :** Corroborée directement avec la base locale PostgreSQL 17 de répétition (`9/9` identifiants entrants `wamid.HBgM...`, `8/8` identifiants sortants `wamid.HBgM...`, `24` webhooks Meta de statut de livraison : `8 sent`, `8 delivered`, `8 read` ; stock `HYD` `12 -> 7` ; `Delivery.status = SENT` pour le workflow médical). Zéro numéro personnel, zéro clé API et zéro dossier patient réel exposés.
- **Vidéo finale améliorée (`predylics-technical-demo-final.mp4`) :**
  - `1920×1080` (`16:9`), `30 fps`, H.264 High Level 4.1 (`yuv420p`, `+faststart`), `77,33 s`, `0` image noire (`blackdetect = 0`).
  - Intègre les séquences authentiques montées du bac à sable Meta WhatsApp (Scènes 2 et 4), des extraits réels de code source colorisés (`service.py`, `language.py`, `persistence.py`, `webhook.py`, `dispatch.py`, `gcs.py`), des rendus authentiques Chrome headless de `/doctor` (Scène 5) et les métriques de tests PG 17 directement réexécutées (Scène 7).
  - Storyboard complet dans `docs/VIDEO_STORYBOARD.md` ; miniature dans `docs/assets/video-final-thumbnail.png`.

---

## B. Synthèse de l'audit et de l'amélioration de la présentation PowerPoint

- **Fichier original audité :** `Predylics_Technical_Presentation.pptx` (`70,122` octets, `13` diapositives, anglais, SHA-256 `F926DE2877DD193E146757E5D0DF736D3D1EFBAB777D065D1DB6FF87A612E679`).
- **Problèmes initiaux identifiés (`docs/PRESENTATION_AUDIT.md`) :**
  - Un bandeau bleu marine recouvrait et masquait les surtitres de section en haut à gauche sur l'ensemble des 11 diapositives claires (`Slides 2–12`).
  - Le lien hypertexte bleu foncé par défaut sur fond sombre `#0F172A` échouait au contrôle de contraste sur la diapositive 13.
  - Zéro note présentateur sur les 13 diapositives ; zéro capture réelle ni extrait de code.
  - Faits obsolètes : `226 TESTS PASSED`, commit `9c5e7f2`, SDK GCS indiqué comme non implémenté, console `/doctor` omise et vérification locale `faster-whisper-base` omise.
- **Présentation finale améliorée (`Predylics_Technical_Presentation_Final.pptx`) :**
  - `14` diapositives (`16:9` grand écran, anglais conservé), notes présentateur sur chaque diapositive, zéro défaut de chevauchement de texte ou de contraste vérifié via export natif Microsoft PowerPoint COM (`docs/assets/presentation-slides/slide_01.png` – `slide_14.png` et `docs/assets/presentation-montage.png`).
  - Intègre du véritable code `reserve_quote()` colorisé (Diapo 5), des captures dédiées de la console `/doctor` (Diapo 8), les métriques de tests vérifiées du commit `487d926` (Diapo 11), de vraies captures anonymisées du bac à sable Meta WhatsApp (Diapo 12) et une séparation transparente entre Implémenté et Proposé sur GCP (Diapo 13).

---

## C. Matrice de cohérence inter-artefacts (Code ↔ Tests ↔ Vidéo ↔ Diapositives)

| # | Affirmation technique | Ancrage code source | Test automatisé / Vérification | Preuve vidéo (`predylics-technical-demo-final.mp4`) | Diapositive (`Predylics_Technical_Presentation_Final.pptx`) | Verdict |
| :-: | --- | --- | --- | --- | --- | :---: |
| 1 | `7 m² STD -> 3 plaques -> 27,60 €` | `src/predylics/orders/service.py` (`L26–L49`) | `tests/orders/test_language.py`, `tests/integration/test_piolet.py` | Scène 2 (`00:05–00:24`, bac à sable Meta réel) et Scène 3A (`00:24–00:29`, code réel) | Diapo 6 (Règles métier déterministes) et Diapo 12 (Preuve bac à sable réel) | **VÉRIFIÉ** |
| 2 | `5 plaques HYD -> 74,00 €` (remplace le Devis 1) | `src/predylics/orders/service.py`, `src/predylics/orders/persistence.py` | `tests/integration/test_piolet.py` | Scène 2 (`00:05–00:24`, bac à sable Meta réel) | Diapo 6 et Diapo 12 | **VÉRIFIÉ** |
| 3 | `5 m² HYD -> 2 plaques -> 29,60 €` (distinct de 5 plaques) | `src/predylics/orders/service.py`, `src/predylics/orders/language.py` | `tests/orders/test_language.py`, `tests/integration/test_piolet.py` | Encart ambre explicite en Scène 2 (étiqueté test PG automatisé) et Scène 3A | Encart ambre explicite en Diapo 6 | **VÉRIFIÉ** |
| 4 | Réservation du stock uniquement après validation du devis explicite (`HYD : 12 -> 7`) | `src/predylics/orders/language.py` (`L50–L53`), `src/predylics/orders/persistence.py` (`L18–L53`) | `tests/integration/test_piolet.py` (incluant le test de confirmation concurrente) | Scène 2 (bac à sable réel + devis inactif rejeté) et Scène 3B (code `reserve_quote`) | Diapo 5 (code `reserve_quote`), Diapo 6 et Diapo 12 | **VÉRIFIÉ** |
| 5 | Le workflow médical ne dépend pas d'un LLM | `src/predylics/prescriptions/*`, `src/predylics/worker.py` | `tests/prescriptions/test_zero_ai.py` (AST + espion d'exécution) | Encart rose explicite `Zero LLM · Zero AI Agent` en Scène 4 | Diapo 2, Diapo 4 (cloison `NO AI`) et Diapo 7 (bandeau Zéro-IA) | **VÉRIFIÉ** |
| 6 | Isolation des jeux d'essai P01 / P02 (`bilan-P01 -> prescription.pdf` ; `bilan-P02` bloqué) | `src/predylics/prescriptions/dispatch.py`, `src/predylics/prescriptions/pdf.py` | `tests/integration/test_prescriptions_flow.py` | Scène 4 (`00:34–00:48`, bac à sable Meta réel synthétique P01/P02) | Diapo 7 et Diapo 12 | **VÉRIFIÉ** |
| 7 | Console intégrée `/doctor` (5 sections, session `HttpOnly`, CSRF, séparation WhatsApp en 3 axes) | `src/predylics/api/doctor_console.py`, `migrations/versions/0005_doctor_contact_number.py` | `tests/integration/test_doctor_console_flow.py` | Scènes 5A et 5B (`00:48–00:57`, captures Chrome locales authentiques) | Diapo 1, Diapo 8 (captures dédiées `/doctor`) et Diapo 9 | **VÉRIFIÉ** |
| 8 | Signature webhook HMAC-SHA256 et garde de taille `1 MiB` | `src/predylics/api/webhook.py` (`L43–L56`) | `tests/api/test_webhook_security.py` | Scène 6A (`00:57–01:02`, code réel) | Diapo 4 et Diapo 9 | **VÉRIFIÉ** |
| 9 | Revalidation en 7 points avant transmission du document, prévention des doublons et réconciliation `UNKNOWN` | `src/predylics/prescriptions/dispatch.py` (`L103–L130`), `src/predylics/worker.py` | `tests/integration/test_prescriptions_flow.py` | Scène 4 et Scène 6A (code `_revalidate_for_dispatch`) | Diapo 3, Diapo 7, Diapo 9 et Diapo 14 | **VÉRIFIÉ** |
| 10 | `GoogleCloudStorageClient` concret intégré dans `Dockerfile` (`[gcs]`), échec sécurisé ADC | `src/predylics/storage/gcs.py` (`L37–L67`), `Dockerfile`, `pyproject.toml` | `tests/storage/test_gcs_storage.py` + contrôle d'import conteneur (`GCS SDK available`) | Scène 6B (`01:02–01:07`, code réel) et Scène 7 | Diapo 4, Diapo 9, Diapo 10 et Diapo 13 | **VÉRIFIÉ (Local/Unitaire/Conteneur ; GCS réel NON EXÉCUTÉ)** |
| 11 | Transcription vocale française locale (`faster-whisper-base`) vs audio mobile réel | `src/predylics/ai/speech.py` | Vérification locale voix Ogg/Opus vers devis (`7 m² STD -> 3 plaques, 27,60 €`) + tests unitaires | Encart transparent de périmètre en Scène 2 et Scène 7 | Note de périmètre explicite en Diapo 10 et Diapo 12 | **VÉRIFIÉ (STT local ; Voix mobile réelle NON EXÉCUTÉE)** |
| 12 | Suite de tests automatisés : `235 passed, 1 skipped` (`190` unitaires + `45` PG 17) | `tests/` sur 108 fichiers formatés | Réexécution directe sur PostgreSQL 17 jetable (`docs/FINAL_ACCEPTANCE_AUDIT.md`) | Scène 1 et Scène 7 | Diapo 1, Diapo 11 et Diapo 14 | **VÉRIFIÉ** |
| 13 | Image Docker de production (`UID 10001`, Python 3.12, `0` PDF/`.env`/clé) | `Dockerfile`, `.dockerignore` | `docker build` + inspection d'image (`docs/FINAL_ACCEPTANCE_AUDIT.md`) | Scène 7 | Diapo 1, Diapo 10 et Diapo 11 | **VÉRIFIÉ** |
| 14 | Terraform GCP (`infra/main.tf` Cloud Run v2 + SA + GCS privé + conteneurs Secret Manager) | `infra/main.tf`, `infra/variables.tf`, `infra/outputs.tf` | `terraform fmt -check`, `init -backend=false`, `validate` (RÉUSSI ; `apply` NON EXÉCUTÉ) | Scène 7 | Diapo 11 et Diapo 13 | **VÉRIFIÉ (HCL validé ; `apply` NON EXÉCUTÉ)** |
| 15 | Workflow CI/CD GitHub Actions vs blocage de facturation du compte | `.github/workflows/ci.yml`, `.github/workflows/deploy.yml` | 100 % des commandes CI réussies localement ; exécution hébergée GitHub `#50868965118` bloquée par la limite de facturation des dépôts privés | Encart transparent de périmètre en Scène 7 | Diapo 11 et Diapo 13 | **VÉRIFIÉ (Parité locale RÉUSSIE ; CI hébergée bloquée par facturation)** |

---

## D. Inventaire des livrables et intégrité des empreintes

| Artefact | Chemin | Statut | Empreinte SHA-256 |
| --- | --- | --- | --- |
| Vidéo source originale *(conservée intacte, locale uniquement)* | `.local/deliverables/predylics-whatsapp-demo.mp4` | Préservée | `78C1968A2E818FC3752022187F65211F1C31623CE2A6B0CE36DA778F6866F214` |
| Présentation source originale *(conservée intacte, locale uniquement)* | `.local/deliverables/Predylics_Technical_Presentation.pptx` | Préservée | `F926DE2877DD193E146757E5D0DF736D3D1EFBAB777D065D1DB6FF87A612E679` |
| **Vidéo de démonstration technique finale** *(locale uniquement)* | `.local/deliverables/predylics-technical-demo-final.mp4` | Générée et contrôlée (`9,316,912` octets) | `3A27BCCC1B56406067A1DB4659A4EE055174A4392F7E8633C5771B114491CB4C` |
| **Présentation technique finale** *(locale uniquement)* | `.local/deliverables/Predylics_Technical_Presentation_Final.pptx` | Générée et contrôlée (`1,914,338` octets) | `4D1D676BF99ACB30C94251343AFFB2065EFA160B9AD15D40C5322F35588F475B` |
| Rapport d'audit vidéo | `docs/submission/VIDEO_AUDIT.md` | Complet | — |
| Storyboard vidéo | `docs/submission/VIDEO_STORYBOARD.md` | Complet | — |
| Montage d'audit vidéo (16 images, local uniquement) | `.local/previews/video-audit-montage.png` | Généré | — |
| Miniature de la vidéo finale (`1920×1080`, locale uniquement) | `.local/previews/video-final-thumbnail.png` | Générée | — |
| Rapport d'audit et de modification de la présentation | `docs/submission/PRESENTATION_AUDIT.md` | Complet | — |
| Montage de la présentation finale (14 diapositives, local uniquement) | `.local/previews/presentation-montage.png` | Généré | — |
| Rendus PNG des diapositives finales (`1920×1080`, locaux uniquement) | `.local/previews/presentation-slides/slide_01.png` – `slide_14.png` | Générés (14 PNG) | — |
| Rapport final de cohérence et de livraison | `docs/submission/VIDEO_AND_PRESENTATION_FINAL_REPORT.md` | Complet | — |

---

## E. Verdict final et guide de partage au recruteur

**Verdict final : `PRÊT AVEC LIMITATIONS DOCUMENTÉES`**

- **Pourquoi c'est prêt :** Chaque exigence centrale couvrant PIOLET, l'automatisation sans IA du workflow médical, la console intégrée `/doctor`, la sûreté transactionnelle PostgreSQL 17, le packaging GCS privé, le durcissement Docker et la validation Terraform est réellement implémentée, vérifiée (`235 passed, 1 skipped`), auditée visuellement et représentée de façon cohérente dans le code, la vidéo et les diapositives.
- **Limitations non bloquantes explicitement documentées :**
  1. `terraform apply` et le déploiement GCP réel (Cloud Run / GCS / Cloud SQL) n'ont pas été exécutés.
  2. Les appels API NVIDIA / TokenRouter réels et l'envoi réel d'une note vocale depuis un téléphone via Meta n'ont pas été exécutés (la transcription STT locale `faster-whisper-base` Ogg/Opus a été vérifiée indépendamment ; la répétition réelle sur le bac à sable Meta a couvert le texte PIOLET et les PDF synthétiques P01/P02).
  3. L'exécution CI hébergée sur GitHub (`#50868965118`) est bloquée par les limites de facturation du compte sur dépôt privé ; 100 % des commandes CI réussissent localement.
- **Comment partager proprement les binaires volumineux avec l'évaluateur (sans alourdir l'historique Git) :**
  - Conserver `predylics-technical-demo-final.mp4` (`~9,4 Mo`) et `Predylics_Technical_Presentation_Final.pptx` (`~1,9 Mo`) hors des commits Git (ou les joindre à une **GitHub Release** privée, par exemple `v1.0-submission`, à l'aide de `gh release create`), OU joindre directement les deux fichiers à l'e-mail de soumission au recruteur avec le lien vers le dépôt GitHub (`https://github.com/MOHAMED-EL-HADDIOUI/predylics-agentic-whatsapp-platform`) après avoir accordé l'accès en lecture au dépôt.
