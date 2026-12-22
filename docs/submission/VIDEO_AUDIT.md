# Audit technique et visuel de la vidéo source (`predylics-whatsapp-demo.mp4` — Archive historique)

> [!NOTE]
> **Archive historique :** audit de la capture brute initiale Meta Sandbox (`65,67 s`, conservée localement hors Git). Pour les démonstrations françaises finales validées, voir [demo/DEMO-REPORT.md](../../demo/DEMO-REPORT.md) et [VIDEO_AUDIT_FR_V2.md](VIDEO_AUDIT_FR_V2.md).

- **Fichier source audité :** `.local/deliverables/predylics-whatsapp-demo.mp4` (local uniquement, conservé intact)
- **Empreinte SHA-256 :** `78C1968A2E818FC3752022187F65211F1C31623CE2A6B0CE36DA778F6866F214`
- **Montage storyboard (aperçu local uniquement) :** `.local/previews/video-audit-montage.png`

## 1. Métadonnées techniques (FFprobe / FFmpeg)

| Propriété | Valeur observée |
| --- | --- |
| Conteneur | MP4 (`isom / avc1`) |
| Durée | `65,67 s` (`1 970` images) |
| Résolution et ratio d'aspect | `1280 × 912` (`80:57` non standard — différent de 16:9) |
| Codec et profil vidéo | H.264 High (`yuv420p`, progressif, `30 fps`, `395 kb/s`) |
| Piste audio | Aucune (`0` piste audio ; vidéo muette) |
| Taille du fichier | `3,272,105 octets` (`3,12 Mo`) |
| Images noires (`blackdetect`) | `0` image noire involontaire |
| Images figées (`freezedetect`, >= 3,0 s) | `7` longues pauses statiques : `5.8s–9.6s` (`3.8s`), `14.5s–17.8s` (`3.3s`), `21.9s–25.4s` (`3.5s`), `29.6s–33.4s` (`3.8s`), `37.7s–45.4s` (`7.8s`), `49.9s–52.9s` (`3.0s`), `53.8s–62.0s` (`8.2s`) |

## 2. Storyboard chronologique et audit scène par scène

| Code temporel | Scène | Interaction visible | Signification technique | Qualité de la preuve | Confidentialité | Amélioration recommandée |
| --- | --- | --- | --- | --- | --- | --- |
| `00:00–00:04` | Carton d'ouverture | `"LIVE META WHATSAPP CLOUD API DEMO — Predylics"` | Présente les Exercices 1 et 2 | Carton statique propre | Propre | Passer à une esthétique d'ingénierie sombre en 1920×1080 avec une hiérarchie plus nette |
| `00:04–00:12` | PIOLET 1/4 | Le client envoie `"Il me faut 7 m² de plaques standard"` au `+1 (555) 201-6486` | Entrée webhook réelle + calcul déterministe `ceil(7/3)=3` plaques = `27,60 €` | Bac à sable Meta authentique | Propre (numéro de test Meta uniquement) | Couper l'attente statique de `3,8 s` ; associer un encart de calcul déterministe |
| `00:12–00:20` | PIOLET 2/4 | `Devis 3` (`3 pièces STD`, `27,60 €`) reçu ; le client envoie `"Non, finalement cinq plaques hydrofuges grand format"` | Invalidation du devis + `5 × 14,80 € = 74,00 €` (`HYD`) | Bac à sable Meta authentique | Propre | Ajouter un encart explicite `5 m² HYD (2 plaques, 29,60 €)` vs `5 plaques HYD (74,00 €)` |
| `00:20–00:28` | PIOLET 3/4 | `Devis 4 • Remplace le devis 3` (`5 pièces HYD`, `74,00 €`) ; le client envoie `"Je Valide le devis 4"` -> `"Votre commande est confirmée !"` | La validation du devis explicite déclenche la réservation du stock atomique sous PostgreSQL (`HYD : 12 -> 7`) | Bac à sable Meta authentique | Propre | Couper la pause statique ; enchaîner avec une présentation de code réel (`service.py`, `persistence.py`) |
| `00:28–00:35` | PIOLET 4/4 | Le client envoie `"Je valide le devis 5"` -> `"Ce devis n'est pas actif."` | Rejette la version de devis inactive (aucune commande en doublon) | Bac à sable Meta authentique | Propre | Conserver un extrait bref comme preuve de protection contre les devis obsolètes/inactifs |
| `00:35–00:39` | Carton intermédiaire | `"EXERCISE 2 — ZERO-AI DETERMINISTIC PIPELINE"` | Transition vers le workflow médical | Fondu intermédiaire très sombre à `t=37s` | Propre | Remplacer par un carton de titre d'ingénierie à fort contraste |
| `00:39–00:51` | Médical 1/3 | Le patient envoie le bilan synthétique `bilan-P01.pdf` (`SIMULATION • SANS VALEUR MÉDICALE`) ; reçoit `prescription.pdf` (`43 Ko`) dans le même fil | Expéditeur vérifié -> SHA-256 PDF -> correspondance P01 -> autorisation du patient -> transmission du document | Bac à sable Meta authentique | Propre (P01 synthétique uniquement) | Couper la pause figée de `7,8 s` (`37.7s–45.4s`) |
| `00:51–00:54` | Médical 2/3 | Aperçu de l'ordonnance transmise `prescription.pdf` : `"Ordonnance fictive • P01"` | Prouve que le PDF transmis correspond à l'ordonnance autorisée pour P01 | Bac à sable Meta authentique | Propre (P01 synthétique uniquement) | Conserver un affichage clair de 2,5 s |
| `00:54–01:02` | Médical 3/3 | Le même expéditeur envoie `bilan-P02.pdf` -> aucune réponse / zéro transmission du document | Incohérence inter-patients `patient_identifier_mismatch` bloquée de manière déterministe | Bac à sable Meta authentique | Propre (P02 synthétique uniquement) | Réduire le gel statique de `8,2 s` (`53.8s–62.0s`) à environ ~3,5 s nets |
| `01:02–01:05` | Carton de clôture | `"226 Automated Tests Passing"` | Résume les résultats | **Métrique OBSOLÈTE** (`226` contre `235 passed, 1 skipped` actuellement) ; SHA de commit manquant | Propre | Mettre à jour vers `235 passed, 1 skipped` (`190` unitaires + `45` PG 17), ajouter le commit `487d926` et des scènes `/doctor` + revue de code |

## 3. Vérification d'authenticité et de confidentialité

- **Classification des séquences :** **Véritable bac à sable Meta WhatsApp Cloud API** (texte PIOLET + PDF médicaux P01/P02).
- **Corroboration indépendante (base PostgreSQL locale de répétition) :**
  - `9/9` lignes `inbox` et `8/8` lignes `outbox` portent de véritables identifiants Meta `wamid.HBgM...`.
  - `24` webhooks Meta de statut de livraison persistés (`8 sent`, `8 delivered`, `8 read`).
  - L'état de la base confirme `Quote 4 (HYD, 5, 7400 cents) = confirmed`, `orders = 1`, `HYD available = 7` (`12 - 5`), `STD available = 40`, et `Delivery(status='SENT', attempts=1)` pour `P01` (`0` transmission du document pour `P02`).
- **Statut de confidentialité :** **RÉUSSI** — Recadrage strict sur le panneau de discussion ; zéro numéro personnel, zéro liste latérale de contacts, zéro jeton d'accès et uniquement des PDF fictifs synthétiques (`SIMULATION • SANS VALEUR MÉDICALE`).
- **Transparence sur l'écart restant :** Aucune note vocale WhatsApp depuis un téléphone réel n'a été enregistrée dans cette vidéo ; le traitement local `faster-whisper-base` d'un audio français Ogg/Opus vers un devis a été vérifié hors ligne et doit être étiqueté comme vérifié localement (jamais présenté comme une capture vocale Meta en direct).
