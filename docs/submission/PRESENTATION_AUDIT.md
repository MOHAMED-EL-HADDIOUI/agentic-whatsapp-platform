# Audit de la présentation PowerPoint (`Predylics_Technical_Presentation.pptx` — Archive historique EN)

> [!NOTE]
> **Archive historique :** audit de la première version anglophone (13 diapositives). Pour la présentation française finale (14 diapositives), voir [FRENCH_PRESENTATION_AUDIT.md](FRENCH_PRESENTATION_AUDIT.md) et [DEMONSTRATION_CONSISTENCY_AUDIT.md](DEMONSTRATION_CONSISTENCY_AUDIT.md#3-audit-du-powerpoint-fran%C3%A7ais).

- **Fichier source audité :** `Predylics_Technical_Presentation.pptx` (conservé intact)
- **Empreinte SHA-256 :** `F926DE2877DD193E146757E5D0DF736D3D1EFBAB777D065D1DB6FF87A612E679`
- **Format et langue :** 13 diapositives, `13.33 × 7.50 in` (`16:9` grand écran), anglais (langue conservée dans la version finale anglophone).

## 1. Constats visuels et structurels (inspection sur rendu natif PowerPoint)

1. **Défaut — Bandeau bleu marine masquant les surtitres en haut à gauche (Diapositives 2 à 12) :** Sur chaque diapositive claire (`#02`–`#12`), un rectangle sombre chevauche le libellé de section en haut à gauche (`01 / OVERVIEW`, `02 / PROBLEM & APPROACH`, etc.), nuisant à la lisibilité du texte.
2. **Défaut — Lien hypertexte bleu par défaut illisible sur fond sombre (Diapositive 13) :** L'URL GitHub en bas à gauche s'affiche dans le bleu par défaut de PowerPoint sur un fond sombre `#0F172A`, ne respectant pas le contraste WCAG.
3. **Absence de notes présentateur (Diapositives 1 à 13) :** Aucune note présentateur n'est présente sur l'ensemble des 13 diapositives.
4. **Absence de preuves visuelles réelles :** La présentation repose uniquement sur des schémas abstraits ; elle ne comporte aucune véritable capture WhatsApp anonymisée, aucune capture réelle de la console `/doctor` et aucun extrait authentique de code source.

## 2. Audit d'exactitude technique par rapport au commit `487d926`

| Diapositive | Affirmation initiale | Réalité observée dans le commit `487d926` | Correction requise |
| :---: | --- | --- | --- |
| 1 | Introduction générique, sans contexte de commit ni de console | Inclut la console `/doctor`, le SDK GCS et 235 tests vérifiés | Moderniser la finition visuelle et les points clés |
| 2–5 | Cadrage principal et flux PIOLET exacts | Exacts ; le remplacement de devis et la validation du devis explicite correspondent | Corriger le chevauchement du rectangle noir en haut à gauche ; clarifier le statut vocal local vs réel |
| 6 | `7 m² STD = €27.60`, `5 m² HYD = €29.60`, `5 HYD panels = €74.00` | **Exact** | Conserver les calculs exacts ; ajouter un ancrage code réel (`orders/service.py`) |
| 7 | Workflow médical sans IA | **Exact**, mais omet la console web intégrée `/doctor` | Conserver le workflow médical sans IA et ajouter une diapositive dédiée à la console `/doctor` |
| 8 | Contrôles de confiance et de fiabilité | **Exact**, ajouter la session `HttpOnly` + CSRF + CSP de `/doctor` | Mettre à jour la matrice de sécurité avec session/CSRF `/doctor` et l'échec sécurisé ADC de GCS |
| 9 | La pile indique `"speech model outputs have not been live-verified"`, omet le SDK GCS et `/doctor` | `faster-whisper-base` vérifié localement sur audio français Ogg/Opus ; `GoogleCloudStorageClient` (`[gcs]`) intégré dans Docker ; `/doctor` servi par FastAPI | Mettre à jour la pile avec précision (en distinguant la vérification STT locale de l'audio mobile Meta réel) |
| 10 | **`226 TESTS PASSED`** (`182` unitaires, `44` PG, `101` fichiers formatés) | **OBSOLÈTE** — Exécution fraîche réelle sur PG 17 : **`235 passed, 1 skipped`** (`190` unitaires + `45` PG 17, `108` fichiers formatés, Alembic `0001`–`0005`, import Docker `google-cloud-storage` vérifié) | Mettre à jour toutes les métriques de vérification aux chiffres exacts observés |
| 11 | Indique `"Concrete google-cloud-storage SDK client wiring"` comme encore requis et `"Live WhatsApp / AI: NOT RUN"` | **OBSOLÈTE** — `GoogleCloudStorageClient` est implémenté, intégré dans `Dockerfile` via `.[gcs]` et testé unitairement et en conteneur (bucket GCP réel toujours NON EXÉCUTÉ). Le **bac à sable** Meta WhatsApp (texte PIOLET + PDF médicaux P01/P02) a fait l'objet d'une répétition réelle ; l'IA réelle et l'audio mobile réel restent NON EXÉCUTÉS | Corriger les deux points avec honnêteté sans surestimer GCP réel ni IA réelle |
| 12 | Guide de démonstration locale (texte seul) | Dispose désormais de captures anonymisées vérifiées du bac à sable Meta réel + console `/doctor` | Afficher les véritables captures WhatsApp anonymisées PIOLET et Workflow médical + preuves `/doctor` |
| 13 | Commit obsolète **`9c5e7f2`**, URL bleue illisible | Le commit vérifié courant est **`487d926`** ; l'URL nécessite un style à fort contraste | Mettre à jour le SHA du commit vers `487d926`, corriger le contraste du lien, ajouter des notes présentateur concises en conclusion |

---

## 3. Rapport des modifications diapositive par diapositive (`Predylics_Technical_Presentation_Final.pptx`)

- **Livrable final (local uniquement) :** `.local/deliverables/Predylics_Technical_Presentation_Final.pptx` (`14` diapositives, `16:9` grand écran, anglais conservé, notes présentateur rédigées sur l'ensemble des 14 diapositives)
- **Vérification visuelle (aperçus locaux uniquement) :** L'ensemble des 14 diapositives a été exporté en PNG `1920×1080` via Microsoft PowerPoint COM (`.local/previews/presentation-slides/slide_01.png` – `slide_14.png`) et inspecté visuellement via `.local/previews/presentation-montage.png` ainsi que par contrôles individuels en pleine résolution.

| Diapo finale | Diapo d'origine | Modifications appliquées et vérification visuelle/technique |
| :---: | :---: | --- |
| **01** | 01 | Couverture enrichie avec encart de synthèse vérifiée (`235` tests, `2` workflows isolés, `5` sections `/doctor`, `UID 10001`), commit `487d926` et notes présentateur concises. |
| **02** | 02 | Correction du chevauchement du bandeau sombre sur le surtitre en haut à gauche ; mise à jour du point sur le workflow médical pour inclure la console `/doctor` intégrée et l'adaptateur concret du SDK GCS. |
| **03** | 03 | Correction du chevauchement d'en-tête ; affinage de la matrice de 4 modes de défaillance avec badges de contrôles déterministes par couleur (arrondi `Decimal`, verrouillage de version, routage médical sans IA, réconciliation `UNKNOWN`). |
| **04** | 04 | Correction du chevauchement d'en-tête ; clarification du diagramme d'architecture à double voie avec cloison rouge explicite **`NO AI`** et barre de persistance mise à jour (`Alembic 0001–0005`, `GoogleCloudStorageClient`). |
| **05** | 05 | Correction du chevauchement d'en-tête ; intégration d'un extrait authentique colorisé de `reserve_quote()` (`src/predylics/orders/persistence.py`, `L18–L53`) accompagné des points clés sur la validation du devis explicite et la sûreté concurrente. |
| **06** | 06 | Correction du chevauchement d'en-tête ; conservation de l'arithmétique exacte vérifiée (`7 m² STD -> 3 plaques -> 27,60 €`, `5 m² HYD -> 2 plaques -> 29,60 €`, `5 plaques HYD -> 74,00 €`, `stock HYD : 12 -> 7`) avec bandeau ambre distinguant surface et plaques. |
| **07** | 07 | Correction du chevauchement d'en-tête ; resserrement de la chaîne déterministe en 6 étapes du workflow médical, isolation des jeux d'essai P01/P02, garanties révocation/prévention des doublons/`UNKNOWN` et bandeau rose de garantie Zéro-IA AST/exécution. |
| **08** | *(Nouvelle)* | **Ajout d'une diapositive dédiée à la console `/doctor`** intégrant deux captures authentiques Chrome headless (`Autorisations` et `Configuration` avec données synthétiques P01/P02) documentant les 5 sections, la séparation en 3 axes des paramètres WhatsApp et le durcissement `HttpOnly` + CSRF + CSP. |
| **09** | 08 | Correction du chevauchement d'en-tête ; extension du tableau des contrôles de sécurité à 6 lignes afin d'inclure `/doctor` `HttpOnly; SameSite=Strict` + CSRF + contrôle de révocation en direct, ainsi que `GoogleCloudStorageClient` création exclusive + échec sécurisé ADC. |
| **10** | 09 | Correction du chevauchement d'en-tête ; rectification des affirmations de pile technique (`faster-whisper-base` vérifié localement sur français Ogg/Opus, LLM réel et audio mobile non exécutés ; `GoogleCloudStorageClient` intégré dans Docker `.[gcs]`). |
| **11** | 10 | Correction du chevauchement d'en-tête ; remplacement des métriques obsolètes `226` par les preuves vérifiées directement sur le commit `487d926` (`235 passed, 1 skipped` — `190` unitaires + `45` PG 17, `108` fichiers Ruff, Alembic `0001–0005`, Docker `UID 10001` + SDK GCS, Terraform `fmt/init/validate`, note honnête sur la facturation CI pour l'exécution `#50868965118`). |
| **12** | 12 | Remplacement de la diapositive textuelle de démonstration par de **véritables captures anonymisées du bac à sable Meta WhatsApp Cloud API** (`docs/assets/demo-piolet-whatsapp.png` et `docs/assets/demo-medical-whatsapp.png`) corroborées par les accusés `wamid.*` en PostgreSQL local (`8 sent / 8 delivered / 8 read`) et une divulgation transparente du périmètre. |
| **13** | 11 | Correction du chevauchement d'en-tête ; correction du statut GCS (déplacement de `GoogleCloudStorageClient` concret + packaging Docker dans *Implémenté et validé localement* ; maintien de `terraform apply`, bucket GCS réel, provisionnement Cloud SQL/worker, OIDC/MFA, CMEK et déblocage de la facturation GitHub dans *Proposé / Suite de mise en production*). |
| **14** | 13 | Correction du lien hypertexte bleu foncé illisible (URL monospace cyan à fort contraste sur carte `#0B1322`), mise à jour du SHA de commit de `9c5e7f2` vers `487d926`, mise à jour du total vérifié à `235 passed, 1 skipped` et ajout d'une note explicite sur l'accès au dépôt privé pour la revue. |
