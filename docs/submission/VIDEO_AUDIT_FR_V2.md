# Audit de la démonstration française V2

**Verdict — PASS pour la vidéo et ses sous-titres.** Les deux insertions de messages commerciaux ont disparu du parcours médical. Le bilan de P02 apparaît seulement lorsque son nom est lisible. L’enregistrement montre la réponse reçue par P01. Le rejet du bilan de P02 et la protection contre les doublons reposent chacun sur une preuve locale distincte.

- Vidéo française V2 (remise séparément, hors Git) : `predylics-technical-demo-final-FR_V2.mp4` · 02:23 · 3 616 906 octets
- Sous-titres français V2 (remis séparément, hors Git) : `predylics-technical-demo-final-FR_V2.srt` · 29 blocs · 2 923 octets
- [Audit indépendant de la V1](DEMONSTRATION_CONSISTENCY_AUDIT.md) · [Rapport des deux vidéos séparées](../../demo/DEMO-REPORT.md) · [Énoncé des deux exercices](../../TEST%20TECHINIQUE.md)

Les médias restent locaux et exclus de Git. Les temps du montage ci-dessous sont en minutes et secondes, fin exclue. Les images sont numérotées à partir de zéro. Les numéros de sous-titres (ST) désignent la V2 sauf mention contraire.

## Corrections vérifiées

| Constat de la V1 | Intervention et source | Contrôle dans la V2 |
|---|---|---|
| **A · C1** · 01:19,033–01:19,333 · images 2371–2379. Les validations des devis 4 et 5 apparaissaient sous le titre de P01. | Sélection directe de la pièce jointe de P01 dans l’original WhatsApp, images 1134–1283. Fenêtre de 490 × 284 pixels à l’origine (760, 552). | **01:19–01:24** · Dès l’image 2370, le cadrage montre le bilan de P01 en cours d’envoi, puis envoyé. Aucune bulle commerciale. |
| **B · C2** · 01:30,033–01:31,700 · images 2701–2750. La confirmation de commande et le refus du devis 5 précédaient la réponse médicale. | Prélèvement après apparition des deux documents, images 1455–1473, fenêtre de 1192 × 414 à (44, 416). Maintien de la dernière image pour lire les noms. Ouverture du PDF aux images 1512–1574, fenêtre de 740 × 392 à (224, 146). | **01:30–01:36** · Dès l’image 2700, le bilan est à droite et la réponse à gauche dans la même conversation. **01:36–01:41** · Le PDF ouvert confirme P01. Aucun message de commande. |
| **C · M1** · 01:41,000–01:41,367 · images 3030–3040. L’annotation P02 était affichée sur le document de P01. | Déplacement du suivi de P01 avant le cas négatif. Départ de l’extrait P02 aux images 1620–1769 de l’original, fenêtre de 490 × 284 à (760, 552). | **01:41–01:47** · Suivi local P01. **01:47–01:52** · Dès l’image 3210, le fichier est `bilan-P02.pdf`. L’expéditeur reste le compte de P01. **01:52–01:58** · Le journal local explique le refus. |

Le montage utilise des coupes, des recadrages, des changements d’échelle et des arrêts sur image. Les annotations restent hors de la zone des messages. Aucun nom de fichier, texte de bulle ou identifiant patient n’a été remplacé. Le film ne reconstitue pas l’attente de la réponse WhatsApp en temps réel.

## Nature des preuves

| Repère | Classe | Portée |
|---|---|---|
| W | `LIVE_WHATSAPP` | Extrait de l’enregistrement Sandbox original (`predylics-whatsapp-demo.mp4`, local hors Git). Les temps source sont donnés en secondes, du premier au dernier instant échantillonné. Aucun nouvel échange Meta pendant la correction. |
| L | `LOCAL_SIMULATION` | Captures de la console et du journal ou résultats de l’application locale sous `.local/revue/`. Le bandeau « SIMULATION LOCALE » distingue cette exécution de l’enregistrement. |
| T | `AUTOMATED_TEST` | Résultat de test vérifié et résumé à l’écran. Le test de doublon est identifié par « TEST AUTOMATISÉ ». |
| S | `STATIC_SCREENSHOT` | Carton ou schéma explicatif sans action exécutée à l’écran. |
| U | `UNVERIFIED` | Accusé de réception du fournisseur pour le rejet P02, fonctionnement en production et déploiement Cloud non établis. Aucune scène ne leur attribue un succès. |

## Visionnage scène par scène

### Introduction et exercice 1 — Commandes PIOLET

| Plan | Temps V2 | ST | Preuve | Action et contrôle visuel | Verdict |
|---|---|---|---|---|---|
| 01 | 00:00–00:06 | 1 | S · Introduction | Annonce les deux parcours distincts. | Conforme |
| 02 | 00:06–00:14 | 2–3 | W · 4,200–11,867 | Demande de 7 m² STD. Trois plaques de 3 m² à 9,20 € donnent 27,60 €. Devis 3 dans le fil existant. | Conforme |
| 03 | 00:14–00:21 | 4–5 | W · 13,900–19,967 | Cinq plaques HYD grand format à 14,80 € donnent 74,00 €. Le devis 4 remplace le 3. | Conforme |
| 04 | 00:21–00:27 | 6–7 | W · 21,267–26,733 | Le client valide explicitement le devis 4. La réponse confirme la commande. | Conforme |
| 05 | 00:27–00:33 | 8 | L · `orders.json` · 1 | Nouveau fil local. Devis 1 à 27,60 €, 12 HYD, aucune réservation. | Conforme |
| 06 | 00:33–00:39 | 9 | L · `orders.json` · 2 | Devis 2 à 74,00 €. Les 12 HYD restent disponibles. | Conforme |
| 07 | 00:39–00:45 | 10 | L · `orders.json` · 3 | Le devis 1 caduc est refusé. Aucune réservation. | Conforme |
| 08 | 00:45–00:51 | 11 | L · `orders.json` · 4 | La validation du devis 2 réserve cinq plaques une seule fois. Le stock HYD passe de 12 à 7. | Conforme |

Les quatre plans locaux expliquent la réservation sans renuméroter le fil Sandbox. Aucun patient, bilan ou document médical n’apparaît dans les plans 02 à 08.

### Transition et exercice 2 — Transmission d’une ordonnance

| Plan | Temps V2 | ST | Preuve | Action et contrôle visuel | Verdict |
|---|---|---|---|---|---|
| 09 | 00:51–00:55 | 12 | S · Intertitre | « Du bilan à l’ordonnance » introduit P01 et le médecin. Fin du fil commercial. | Conforme |
| 10 | 00:55–01:00 | 13 | L · `config.png` | La console distingue le contact professionnel, l’identifiant Meta et le numéro patient. La capture montre les réglages disponibles. | Conforme |
| 11 | 01:00–01:05 | 14 | L · `input.png`, `patients.png` | Association de P01 à un numéro fictif, puis inscription active. | Conforme |
| 12 | 01:05–01:08 | 15 | L · `upload.png` | Sélection de `ordonnance-P01.pdf` pour P01. | Conforme |
| 13 | 01:08–01:10 | 16 | L · `pending.png`, `cut_pending.png` | Version 1 en attente d’accord. Le dépôt ne vaut pas autorisation. | Conforme |
| 14 | 01:10–01:15 | 17 | L · `approve.png` | Le dialogue de validation du médecin indique P01 et la version 1. | Conforme |
| 15 | 01:15–01:19 | 18 | L · `authorized.png` | Autorisation accordée et révocable. | Conforme |
| 16 | 01:19–01:24 | 19 | W · 37,800–42,767 | P01 envoie `bilan-P01.pdf`. Seul le document attendu est visible. | Conforme |
| 17 | 01:24–01:30 | 20 | L · `history.png`, `cut_match.png` | Journal du scénario local P01. Autorisation, identité reconnue (`MATCHED`), bilan accepté (`ACCEPTED`) et mise en file. | Conforme |
| 18 | 01:30–01:36 | 21 | W · 48,500–49,100 | Même fil. Le bilan de P01 est à droite, le fichier reçu `prescription.pdf` à gauche. | Conforme |
| 19 | 01:36–01:41 | 22 | W · 50,400–52,467 | Le contenu de l’ordonnance fictive ouverte identifie P01 malgré le nom générique du fichier reçu. | Conforme |
| 20 | 01:41–01:47 | 23 | L · `cut_status.png` | Historique P01 avec une tentative et statut `SENT` du transport de test. | Conforme |
| 21 | 01:47–01:52 | 24 | W · 54,000–58,967 | Le même compte P01 soumet `bilan-P02.pdf`. Le cadrage démontre seulement l’envoi du bilan. | Conforme |
| 22 | 01:52–01:58 | 25 | L · `cut_denied.png` | Rejet local `REJECTED` pour `patient_identifier_mismatch`. L’identité du document diffère de celle de l’expéditeur. | Conforme |
| 23 | 01:58–02:04 | 26 | T · [Doublon concurrent](../../tests/integration/test_medical_workflow.py#L497) | Deux soumissions du même bilan de P01 avec des identifiants de message distincts. Un seul envoi local. | Conforme |

Les plans 09 à 23 ne contiennent ni produit, ni prix, ni devis, ni stock PIOLET. Les captures de la console et du journal illustrent le scénario reproduit localement. Elles ne permettent pas de rattacher un événement de base de données à une transaction Meta. La preuve de réception par P01 vient des plans 18 et 19.

Le [test des deux patients](../../tests/integration/test_medical_workflow.py#L170) vérifie également les associations légitimes, les croisements et le rejeu. Le test présenté au plan 23 vérifie une seule réception logique, une livraison et un appel d’envoi, avec trace de suppression du doublon. Le rejet pour discordance et la déduplication ont donc des justifications séparées.

### Architecture, résultats et conclusion

| Plan | Temps V2 | ST | Preuve | Action et contrôle visuel | Verdict |
|---|---|---|---|---|---|
| 24 | 02:04–02:11 | 27 | S · Schéma partagé | Vérification de la signature des messages et contraintes de persistance. Les règles métier des deux exercices restent distinctes. | Conforme |
| 25 | 02:11–02:18 | 28 | T · Régression antérieure | 257 réussites et un [test WhatsApp direct ignoré](../../tests/whatsapp/test_live_smoke.py#L20). La validation en production reste ouverte. | Conforme |
| 26 | 02:18–02:23 | 29 | S · Conclusion | « Deux parcours, deux décisions distinctes ». Le client valide le devis actif. Le médecin autorise l’ordonnance de P01 dans la console. | Conforme |

## Sous-titres et cohérence du récit

Les 28 blocs de la V1 ont été confrontés aux actions affichées. La V2 contient 29 blocs. La piste française extraite du MP4 restitue les mêmes textes, sauts de ligne et horaires que le SRT externe après normalisation des fins de ligne.

| ST V1 | ST V2 | Décision |
|---|---|---|
| 1–11 | 1–11 | Introduction et commande. Les ST 3, 4, 5 et 7 démarrent à 00:11,440, 00:14,600, 00:17,940 et 00:25,170, dès que la preuve visuelle correspondante est disponible. Les deux numérotations de devis restent explicites. |
| 12–14 | 12–14 | Transition vers le médecin, réglages et inscription fictive de P01. |
| 15 | 15–16 | Séparation de la sélection du fichier et de l’attente d’autorisation. |
| 16–19 | 17–20 | Dialogue, accord, bilan de P01 et journal local. Le texte suit la nature de chaque preuve. |
| 20–21 | 21 | Un seul bloc décrit les deux documents déjà visibles ensemble dans le fil. |
| 22 | 22 | Identification de P01 dans le PDF ouvert. |
| 23 | 24 | L’envoi du fichier de P02 est décrit sans conclure à l’absence de réponse dans la partie hors champ. |
| 24 | 25–26 | Distinction entre rejet local pour discordance et résultat du test automatisé de doublon. |
| 25 | 23 | Suivi local de P01 replacé avant l’arrivée du bilan de P02. |
| 26–28 | 27–29 | Décalage après insertion du test, résultat de la régression et conclusion séparant les rôles. |

Le premier bloc commence à 00:00,040 et le dernier se termine à 02:22,940. Aucun chevauchement, aucun dépassement de scène. Les blocs occupent au plus deux lignes de 46 caractères chacune, avec un maximum de 17,14 caractères par seconde. Le contrôle lexical et la revue des images ne montrent aucun vocabulaire de commande dans la séquence médicale, ni de référence médicale dans la commande.

## Contrôle technique du fichier final

| Vérification | Résultat |
|---|---|
| Image et cadence | H.264, `yuv420p`, 1920 × 1080, 16:9, 30 images/s constantes, durée de 143,000 s. |
| Lecture intégrale | Décodage FFmpeg avec arrêt sur erreur, de l’image 0 à 4289. Les 4 290 horodatages successifs vont de 0 à 142,966667 s. Aucune image manquante, aucune erreur de décodage. |
| Contrôle visuel | Revue chronologique sur cinq planches du fichier encodé, sous-titres affichés, à raison d’une image par seconde. Inspection des limites des extraits WhatsApp et des trois intervalles signalés en V1. Comparaison informatique des fonds graphiques sur les 4 290 images. |
| Fidélité des extraits | Les 1 260 images des sept extraits WhatsApp, y compris les arrêts sur image, ont été comparées aux fenêtres de l’original ramenées à 360 × 128 en RVB. L’écart absolu moyen le plus élevé sur une image est de 0,445 sur 255 après réencodage. |
| Noir | Aucune plage noire détectée avec `blackdetect=d=0.01:pix_th=0.08:pic_th=0.98`. |
| Son | Aucune piste audio dans la V1 française, l’enregistrement WhatsApp ou la V2. La synchronisation audio/vidéo est sans objet. |
| Texte | Piste `mov_text` française (`fra`) activée par défaut et SRT externe UTF-8. Les 29 blocs concordent. |

### Intégrité et limites

Les empreintes SHA-256 des 214 fichiers inventoriés avant montage sont inchangées, y compris les originaux français et anglais, les captures, l’enregistrement WhatsApp et le PowerPoint français. Les copies finales sont identiques aux fichiers contrôlés.

| Fichier | SHA-256 |
|---|---|
| `predylics-technical-demo-final-FR_V2.mp4` | `72699eb153f241c744625fc9dc98ae5c813ba37fa883e5606ec8f3a02b331d29` |
| `predylics-technical-demo-final-FR_V2.srt` | `532a4b1b670b80926a372a49084a1e9e44ba9a04142fd454d50837f38292c806` |
| `predylics-whatsapp-demo.mp4` | `78c1968a2e818fc3752022187f65211f1c31623ce2a6b0ce36da778f6866f214` |

Le résultat de 257 réussites et 1 test ignoré provient de la régression documentée dans l’audit indépendant et du journal local `.local/revue/pytest.log`. La correction vidéo n’a pas relancé la suite applicative. Le test direct facultatif était désactivé.

La comparaison avec les diapositives 3–4 et 6–10 ne révèle aucune contradiction critique avec la V2. Le PowerPoint conserve son évaluation antérieure `PASS_WITH_MINOR_ISSUES` et son contenu d’origine. Aucun changement du code, des tests, des migrations, de l’infrastructure ou de l’index Git n’a été nécessaire.
