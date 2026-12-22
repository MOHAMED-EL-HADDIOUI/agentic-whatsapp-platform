# Audit indépendant de cohérence des démonstrations Predylics

> [!NOTE]
> **Statut historique V1 (remédié) :** cet audit indépendant porte sur la **vidéo V1** (`FAIL` sur les défauts C1/C2/M1) et sur le **PowerPoint FR** (`PASS_WITH_MINOR_ISSUES`). Les défauts vidéo signalés ont été **entièrement corrigés** dans la vidéo unifiée V2 ([VIDEO_AUDIT_FR_V2.md](VIDEO_AUDIT_FR_V2.md) — **PASS**) puis remplacés pour la remise finale par **deux démonstrations vidéo françaises indépendantes** ([demo/DEMO-REPORT.md](../../demo/DEMO-REPORT.md) — 0 mélange inter-exercices).

**22 décembre 2026 · Verdict global V1 `FAIL` (remédié) · Vidéo V1 `FAIL` → V2 `PASS` · PowerPoint `PASS_WITH_MINOR_ISSUES`**

Deux extraits de l’exercice médical montrent des messages de commande PIOLET. Le premier ne montre même pas encore le bilan annoncé. Le second place une confirmation de commande et un refus de devis au-dessus du bilan. **59 images sur 4 110 sont concernées, soit 1,97 s.** Cela suffit à invalider la séparation visuelle exigée, même si les documents médicaux apparaissent ensuite. Un troisième défaut, distinct, annonce P02 alors que P01 reste à l’image pendant 11 images.

La présentation française ne contient aucune capture de commande dans les diapositives médicales. À **01:31,700** du film et sur la **diapositive 8**, on voit bien le bilan P01 et la réponse PDF dans le même fil. Le PDF ouvert affiche P01. Le mélange visuel ne démontre ni une erreur de routage informatique ni une transmission au mauvais patient.

## 1. Référentiel et méthode

- [Énoncé original](../../TEST%20TECHINIQUE.md), [guide PIOLET](../exercises/EXERCISE_1_PIOLET.md) et [guide médical](../exercises/EXERCISE_2_MEDICAL.md) relus avant comparaison.
- **Exercice 1.** Le client commande des matériaux. Le catalogue fixe les surfaces, les prix et le stock. Le devis actif exige une validation explicite. Le fil enregistré contient les devis **3 puis 4**. Un autre fil, local, commence à **1 puis 2**.
- **Exercice 2.** Le médecin inscrit le patient et autorise une version de son ordonnance. Le numéro de l’expéditeur, le compte professionnel, le bilan et l’autorisation déterminent la réponse. L’identifiant lu dans le PDF ne suffit pas à authentifier l’expéditeur.
- **Commun.** La [normalisation des événements](../../src/predylics/whatsapp/events.py#L102) prévoit un mode partagé. Le texte et l’audio vont aux commandes, les documents à la voie médicale. La présence d’un ancien devis dans le fil source est compréhensible. Sa présence à l’écran comme illustration d’un acte médical est trompeuse.
- **Contrôle du MP4.** Décodage à 30 images/s, comparaison des empreintes des 4 110 images avec les 24 segments locaux, revue visuelle par scène, puis examen des changements d’image dans les extraits WhatsApp. Seconde vérification des bornes par indices absolus. Les intervalles ci-dessous incluent le début et excluent la fin. Les temps sont arrondis à la milliseconde et les images numérotées depuis zéro.
- **Sous-titres.** Les 28 entrées de la piste française `mov_text` et du SRT externe concordent après normalisation des retours à la ligne. Les numéros ST ci-dessous désignent les deux pistes. Les titres et légendes permanentes ont été comparés au contenu animé, y compris avant l’apparition des bulles.
- **Présentation.** Lecture du PPTX livré, des textes, des notes des 14 pages et des relations d’images. Revue visuelle des 14 rendus PowerPoint correspondants. Les 11 images intégrées correspondent aux recadrages locaux. Les pixels de ces recadrages ont été comparés aux images parentes. Aucune transition ni animation PowerPoint enregistrée. L’ordre est celui des pages.
- **Sources.** Le film WhatsApp fourni est déjà monté. Les anciennes versions anglaise et française de 77,33 s comportent aussi de l’historique PIOLET dans leur partie médicale. Elles ne constituent pas deux répétitions indépendantes. Le montage intermédiaire local, les extraits, captures et données de simulation ont été distingués des sources Meta. Aucun nouvel appel Meta, aucune consultation de données réelles ni aucune modification des livrables.

### Fichiers contrôlés dans `.local/deliverables/`

| Fichier | SHA-256 |
|---|---|
| `predylics-technical-demo-final-FR.mp4` | `21ef97611726a2bda899c91c27cd5be59867960aa01357747a8b54a5cb87b545` |
| `predylics-technical-demo-final-FR.srt` | `f73616834594dd75c753282f54d9bdfc2949eca773a98a2305df393c760f36d8` |
| `Predylics_Technical_Presentation_Final_FR.pptx` | `3d15d70fea9997a19c29fa4bfaf538f6b6662d27f858ceb275e38f53456d793c` |
| `predylics-whatsapp-demo.mp4` | `78c1968a2e818fc3752022187f65211f1c31623ce2a6b0ce36da778f6866f214` |

### Classement des preuves

Chaque action reçoit une seule classe. Une scène de synthèse renvoie aux actions déjà classées. Les codes courts servent seulement à alléger les tableaux.

| Code | Classe | Portée |
|---|---|---|
| W | `LIVE_WHATSAPP` | Interaction visible dans l’enregistrement du Sandbox Meta fourni. Ce classement ne certifie ni les lignes de base ni les accusés réseau. |
| L | `LOCAL_SIMULATION` | Exécution de l’application avec transport de test, signalée comme telle. Les captures de console sont reliées au scénario exécuté. |
| T | `AUTOMATED_TEST` | Comportement établi par les tests, sans l’attribuer à la répétition enregistrée. |
| S | `STATIC_SCREENSHOT` | Image ou schéma seul, sans preuve d’exécution de l’action concernée. |
| U | `UNVERIFIED` | Action ou propriété que les preuves disponibles ne permettent pas de certifier. |

**Sources des tableaux.** « Source » désigne `predylics-whatsapp-demo.mp4`, durée 65,67 s. Les temps source sont en secondes. « Revue » désigne `.local/revue/`. Le fichier `sc.json` renseigne les points d’entrée du montage. Les contrôles ont porté sur les images décodées du MP4 final.

## 2. Vidéo française, scène par scène

### Ouverture et exercice 1

| Temps | Scène | Exercice annoncé | Contenu réellement visible | Source de preuve | Verdict |
|---|---|---|---|---|---|
| 00:00–00:06 | 01 · ST 1 | Les deux | Deux objectifs identifiés séparément, commande et PDF. | S · Carton d’ouverture | Conforme |
| 00:06–00:14 | 02 · ST 2–3 | PIOLET | 7 m² STD, 3 plaques à 9,20 €, 27,60 €. Le devis 3 mentionne le précédent n° 2. | W · Source 4,20–11,90 | Bon contexte. ST 3 anticipé |
| 00:14–00:21 | 03 · ST 4–5 | PIOLET | Cinq plaques hydrofuges grand format à 14,80 €. Le devis 4 remplace le 3 pour 74,00 €. | W · Source 13,90–20,00 | Bon contexte. ST 4–5 anticipés |
| 00:21–00:27 | 04 · ST 6–7 | PIOLET | Validation du 4, puis confirmation de commande à gauche. Aucun compteur de stock dans WhatsApp. | W · Source 21,25–26,75 | Bon contexte. ST 7 anticipé |
| 00:27–00:33 | 05 · ST 8 | PIOLET local | Fil neuf, devis 1 STD à 27,60 €. 12 HYD et zéro réservation. | L · Revue, `orders.json`, entrée 1 | Conforme |
| 00:33–00:39 | 06 · ST 9 | PIOLET local | Devis 2 HYD à 74,00 €. Le premier est remplacé. Le stock reste à 12. | L · Entrée 2 | Conforme |
| 00:39–00:45 | 07 · ST 10 | PIOLET local | Tentative de validation du 1 refusée. Le 2 reste actif. Aucune réservation. | L · Entrée 3 | Conforme |
| 00:45–00:51 | 08 · ST 11 | PIOLET local | Validation du 2, réponse de confirmation, 12 → 7 HYD, une réservation. | L · Entrée 4 | Conforme |

Aucun bilan, patient ni acte d’autorisation médicale n’apparaît dans ces sept scènes de commande. MINI est une référence du catalogue, sans commande dans le scénario demandé.

### Transition et exercice 2

| Temps | Scène | Exercice annoncé | Contenu réellement visible | Source de preuve | Verdict |
|---|---|---|---|---|---|
| 00:51–00:55 | 09 · ST 12 | Médical | Carton consacré au médecin, au patient et à l’application. Changement de titre et de couleur. | S · Transition | Conforme |
| 00:55–01:00 | 10 · ST 13 | Médical local | Console de configuration. Le contact du médecin est non défini. L’identifiant Meta de test et le numéro patient sont distincts. | L · Revue, `config.png` | Interface démontrée, aucune sauvegarde du contact montrée |
| 01:00–01:05 | 11 · ST 14 | Médical local | Formulaire P01 et fiche active après inscription avec numéro fictif. | L · `input.png`, `patients.png` | Conforme |
| 01:05–01:10 | 12 · ST 15 | Médical local | P01 sélectionné avec `ordonnance-P01.pdf`. La vue montre la sélection. Le dépôt en attente est corroboré par la capture suivante du scénario local. | L · `upload.png`, `pending.png` | Conforme, état intermédiaire hors montage |
| 01:10–01:15 | 13 · ST 16 | Médical local | Dialogue d’accord pour P01, version 1. Le bouton est visible. La capture ne montre pas le mouvement du clic. | L · `approve.png`, `demo.py` ligne 72 | Conforme avec le résultat suivant |
| 01:15–01:19 | 14 · ST 17 | Médical local | Version 1 autorisée pour P01 et révocable. | L · `authorized.png` | Conforme |
| 01:19–01:24 | 15 · ST 18 | Médical WhatsApp | D’abord les demandes de validation des devis 4 et 5 sous la légende P01. Le bilan P01 apparaît ensuite. | W · Source 37,34–42,19 | **Échec critique C1** |
| 01:24–01:30 | 16 · ST 19 | Médical local | Journal lu du bas vers le haut. Autorisation, identité reconnue, bilan accepté et mise en file. Les lignes montrées ne suffisent pas seules à identifier P01. | L · `history.png`, extrait `cut_match.png` | Conforme avec la fiche et le suivi locaux |
| 01:30–01:36 | 17 · ST 20–21 | Médical WhatsApp | Confirmation de commande, devis 5 et refus au-dessus du bilan. Puis le bilan à droite et `prescription.pdf` à gauche. | W · Source 46,45–49,13 | **Échec critique C2** |
| 01:36–01:41 | 18 · ST 22 | Médical WhatsApp | La vue du fichier ouvert indique « Ordonnance fictive • P01 ». La source comporte une coupe avant cette vue. | W · Source 50,35–52,50 | Conforme visuellement. Continuité binaire non prouvée |
| 01:41–01:46 | 19 · ST 23 | Médical WhatsApp | Le libellé P02 accompagne d’abord le bilan P01. Puis apparaît bien `bilan-P02.pdf`. Le cadrage à droite exclut la zone de réception. | W · Source 53,40–58,20 | **Décalage M1 et limite M2** |
| 01:46–01:52 | 20 · ST 24 | Médical local | Le journal affiche `REJECTED` et `patient_identifier_mismatch`. Le commentaire ajoute le rejeu, distinct de ce refus. | L · `cut_denied.png`, séquence de `demo.py` | Motif correct. Preuve du rejeu indirecte M3 |
| 01:52–01:58 | 21 · ST 25 | Médical local | P01, statut `SENT`, une tentative. Le transport simulé est explicitement indiqué. | L · `cut_status.png` | Conforme. Aucun reçu Meta déduit |

### Architecture et conclusion

| Temps | Scène | Exercice annoncé | Contenu réellement visible | Source de preuve | Verdict |
|---|---|---|---|---|---|
| 01:58–02:05 | 22 · ST 26 | Socle commun | Signature et unicité des entrées, verrouillage du stock côté commandes, vérification du PDF sans IA côté médical. | T · Tests des deux voies et d’architecture | Conforme |
| 02:05–02:12 | 23 · ST 27 | Vérifications communes | 257 réussites, un test réel ignoré et traitement des issues incertaines. Le lien Cloud Run–identité est décrit uniquement par configuration. | T · Régression et réconciliation. S · Schéma Terraform | Conforme, déploiement annoncé à vérifier |
| 02:12–02:17 | 24 · ST 28 | Les deux | Deux lignes distinctes résument le stock et l’ordonnance. Le titre « Deux décisions vérifiables dans le même fil » peut suggérer une seule autorisation dans WhatsApp. | S · Synthèse des actions ci-dessus | Ambiguïté M4 |

## 3. Audit du PowerPoint français

Les titres, les légendes et les notes ont été lus séparément. Les captures intégrées ont été identifiées par leur contenu binaire, indépendamment des noms de diapositives. Les désignations de fichiers ci-dessous renvoient à la revue locale.

| Diapositive | Exercice visé | Preuve réelle | Cohérence du contenu et des notes | Verdict |
|---|---|---|---|---|
| 1 | Les deux | S · Deux objectifs et mention des deux modes | Les notes distinguent la répétition Meta de la base locale. | Conforme |
| 2 | PIOLET | L · Calculs du scénario reproduit, devis 1 et 2 | Le rappel des 6 m² couverts par deux plaques explique l’arrondi. Les cinq HYD sont des pièces. | Conforme |
| 3 | PIOLET | W · `cut_chat.png`, extrait du [PNG PIOLET](../assets/demo-piolet-whatsapp.png) | Messages de construction uniquement. La note situe correctement les versions 3 et 4 et sépare la mesure de stock. | Conforme |
| 4 | PIOLET | L · Quatre mesures de stock. T · Voix et texte dans la note | Les quatre lignes concordent avec les réponses et mesures. La transcription de test est signalée. | Conforme |
| 5 | Médical | T · Règles d’inscription, autorisation, réponse, P02 valide et refus | La note réserve le succès de P02 aux tests. Aucun devis dans ce parcours. | Conforme |
| 6 | Médical | L · `cut_config.png` et `cut_input.png` | Contact, identifiant technique et numéro de P01 distincts. La note explique l’inscription. L’écran ne démontre pas la sauvegarde d’un numéro professionnel. | Conforme dans cette limite |
| 7 | Médical | L · `cut_upload.png` et `cut_approve.png` | Nom du PDF, P01 et version 1 cohérents. La note distingue le dépôt en attente de l’accord du médecin. | Conforme |
| 8 | Médical | W · `cut_pair.png` et `cut_doc.png` | Les images parentes correspondent pixel par pixel aux images source à 49,10 s et 51,00 s. Le bilan, la réponse et le document P01 sont lisibles. Aucune bulle PIOLET. La note décrit la séquence montée. | Conforme |
| 9 | Médical | L · `cut_match.png` et `cut_status.png` | Journal et suivi issus de la même session locale. Le rapprochement du destinataire et de l’empreinte est vérifié dans le scénario. La note exclut un accusé Meta. | Conforme |
| 10 | Médical | W · Bilan P02 à gauche. L · Refus et rejeu à droite et en note | `cut_p02.png` exclut les anciennes bulles PIOLET. `cut_denied.png` montre le rejet. La note distingue l’exécution locale, mais seule la trace du rejet est reproduite ici. | Réserve mineure M3 |
| 11 | Commun | S · Diagramme WhatsApp → FastAPI → PostgreSQL → traitement | Le schéma et les notes séparent correctement le socle de l’interprétation de commande et du contrôle médical. | Conforme |
| 12 | Commun et médical | T · Unicité, droits sur le PDF, état incertain, session | Le premier contrôle est commun. Les trois suivants sont illustrés par la voie médicale. La note confirme l’obligation de vérification manuelle. | Réserve de périmètre M5 |
| 13 | Commun | S · Description de Terraform et de GitHub Actions | Les notes précisent la référence du compte de service et l’absence de lancement distant pendant la vérification. | Conforme |
| 14 | Les deux | T · Résultats. W · Échanges visibles. L · Stock et contrôles médicaux | La synthèse sépare ces sources. La note limite les résultats à l’environnement vérifié. Aucun déploiement revendiqué. | Conforme |

**Ordre narratif.** Les pages 2–4 vont du scénario de référence à la capture puis à la mesure locale. Le film montre d’abord la capture. Les pages 5–10 vont de la configuration à la réception puis aux contrôles. Le film intercale l’identité avant la réponse. Ces différences d’ordre restent compatibles avec les faits. Le passage 4 → 5 est explicite. La page 8 utilise des images propres là où le plan 17 commence trop tôt.

## 4. Contrôle des faits dans le dépôt

### Catalogue, devis et réservation

Le [catalogue](../../src/predylics/orders/seed.py#L14) fixe STD à 3 m², 9,20 € et 40 unités, HYD à 3 m², 14,80 € et 12 unités, MINI à 1,5 m², 8,90 € et 20 unités. La [fonction de calcul](../../src/predylics/orders/service.py#L30) arrondit la surface au supérieur. Elle conserve le nombre entier de pièces. Ainsi 7 ÷ 3 donne 3 plaques après arrondi et 3 × 9,20 € donne 27,60 €. Les cinq HYD font 74,00 €. Cinq **mètres carrés** de HYD auraient donné seulement deux plaques à 29,60 €.

Le [service](../../src/predylics/orders/service.py#L59) refuse une version inactive. La [transaction](../../src/predylics/orders/persistence.py#L13) vérifie le fil, la version, le prix et la disponibilité avant de débiter le stock. Les quatre entrées de `orders.json` indiquent 12, 12, 12 puis 7 HYD et 0, 0, 0 puis 1 réservation. La simulation finit avec le devis 1 remplacé et le 2 confirmé. Le [test du parcours](../../tests/integration/test_piolet.py#L115) vérifie également le rejet d’une confirmation ambiguë, la répétition et les 40 STD restants. Le refus du n° 5 après confirmation du 4 dans le film source ne prouve pas à lui seul le refus du premier devis remplacé.

### Contrôle direct des quatre fichiers fictifs

Lecture du texte interne et calcul des empreintes SHA-256 des fichiers du dépôt. Les préfixes suivants utilisent les 16 premiers caractères hexadécimaux.

| Fichier | Identité et contenu extraits | SHA-256, préfixe |
|---|---|---|
| [bilan-P01.pdf](../../bilan-P01.pdf) | Bilan fictif P01, marqueur fictif Z égal à 1 unité | `b5b98f31b4cb1fa4` |
| [ordonnance-P01.pdf](../../ordonnance-P01.pdf) | Ordonnance fictive destinée à P01, sans traitement | `3c92063c67e63912` |
| [bilan-P02.pdf](../../bilan-P02.pdf) | Bilan fictif P02, marqueur fictif Z égal à 2 unités | `530e0710c5c2e099` |
| [ordonnance-P02.pdf](../../ordonnance-P02.pdf) | Ordonnance fictive destinée à P02, sans traitement | `11f4eb628b262afb` |

Les quatre fichiers indiquent « EXERCICE 02 » et sont sans valeur médicale. Leur texte extrait contient aussi la mention de gabarit « CHANTIER / SOFTWARE ENGINEER & AGENTIC AI ». Elle ne porte aucune donnée de commande et n’est pas visible dans les extraits médicaux retenus. Elle ne justifie pas de modifier les jeux d’essai. Aucun de ces PDF ne fournit une inscription WhatsApp, une autorisation médicale ou un reçu d’envoi.

### Chaîne médicale et séparation des preuves

1. **Inscription et accord.** Le [service médical](../../src/predylics/prescriptions/service.py#L165) rattache le numéro à l’identité clinique. Lors du dépôt, il confronte l’identifiant extrait au patient, stocke le document et crée une autorisation en attente. [L’accord explicite](../../src/predylics/prescriptions/service.py#L491) la fait passer à l’état autorisé. Le [test de la console](../../tests/integration/test_doctor_console_flow.py#L101) vérifie inscription, contact, dépôt, accord et révocation.
2. **Bilan et identité.** Le [gestionnaire](../../src/predylics/prescriptions/handler.py#L118) contrôle le compte et l’inscription avant téléchargement. Le [validateur PDF](../../src/predylics/storage/pdf.py#L59) exige une identité unique. Le [rapprochement](../../src/predylics/prescriptions/handler.py#L276) refuse le code P02 pour l’expéditeur P01. Le choix de l’ordonnance dépend ensuite des droits actifs et du patient.
3. **Traçabilité locale.** Les captures de la session du 22 décembre 2026 montrent l’inscription P01, le dépôt de la version 1, son autorisation à 18:30:38 puis le traitement à 18:30:42. Le fragment d’empreinte visible `3c92063c…48e2` concorde avec l’ordonnance P01. Le journal montre la correspondance d’identité, puis l’acceptation du bilan. Le refus du bilan discordant est un autre événement. Le suivi affiche une tentative simulée pour P01. Il n’y a pas lieu de joindre ces événements locaux à des identifiants Meta réels.
4. **Destinataire et intégrité.** Le [distributeur](../../src/predylics/prescriptions/dispatch.py#L103) vérifie le lien entre inscription et message initial, le patient du bilan, l’autorisation et le propriétaire de l’ordonnance. Le [stockage](../../src/predylics/storage/store.py#L135) compare l’empreinte du document relu. Le [client WhatsApp](../../src/predylics/whatsapp/client.py#L420) reçoit le destinataire et le nom de fichier. La vue P01 ouverte corrobore la réception du bon document. Aucune copie binaire téléchargée depuis le Sandbox n’a été rapprochée de l’original pendant cet audit.
5. **Rejeu et concurrence.** [L’entrée](../../src/predylics/messaging/ingress.py#L70) déduplique par compte et identifiant de message. Les [contraintes](../../src/predylics/prescriptions/models.py#L211) protègent aussi le bilan, le reçu et la livraison. Dans la revue locale, `demo.py` lignes 77–91 utilise un transport d’enregistrement, soumet P01, répète le message P01 et soumet le bilan P02 depuis P01. L’assertion finale porte sur un envoi, le destinataire et l’empreinte. Le journal de rejet ne constitue pas une trace de rejeu.
6. **Contrôle indépendant.** Le [test des deux paires](../../tests/integration/test_medical_workflow.py#L170) soumet les deux croisements, un inconnu, un P01 rejoué et un P02 légitime. Il exige exactement deux livraisons horodatées `SENT` et compare pour chaque destinataire l’empreinte de son ordonnance. Les tests du même fichier couvrent la révocation après mise en file, le doublon concurrent, le fichier altéré et l’incertitude réseau. Le [test d’architecture](../../tests/test_architecture.py#L154) contrôle l’absence d’import transitif d’IA.

**Résultat de la réexécution indépendante** — 257 tests réussis, 1 ignoré en 52,79 s, code de sortie 0. Exécution de `.venv/Scripts/python.exe -m pytest -p no:cacheprovider -q -rs` avec répertoire temporaire dédié, PostgreSQL 17 isolé et `WHATSAPP_LIVE_TESTS=false`. Le [test facultatif en direct](../../tests/whatsapp/test_live_smoke.py#L20) est le seul ignoré. Le serveur de test a été arrêté. Ce contrôle confirme les règles exercées par les tests, sans authentifier rétroactivement un accusé Meta.

### Attribution univoque des actions et limites

| Action précise | Classe |
|---|---|
| Demande STD, réponse n° 3, modification HYD, réponse n° 4, validation du 4, confirmation dans le fil et tentative inactive n° 5 dans la source | `LIVE_WHATSAPP` |
| Numérotation 1 et 2, caducité, refus du 1, validation du 2, débit 12 → 7 et réservation unique du fil local | `LOCAL_SIMULATION` |
| Consultation de la configuration, inscription de P01, dépôt, autorisation et contrôle de la version active dans la console filmée | `LOCAL_SIMULATION` |
| Modification effective du contact du médecin, révocation, expéditeur inconnu, succès P02 → P02, concurrence, blocage des réessais incertains et voix simulée | `AUTOMATED_TEST` |
| Transmission du bilan P01, réception visible de la réponse PDF, vue de l’ordonnance P01 et émission du bilan discordant P02 | `LIVE_WHATSAPP` |
| Identification interne de P01, rapprochement, contrôle d’empreinte, tentative unique, rejet motivé du bilan P02 et rejeu sans deuxième envoi dans la session de démonstration | `LOCAL_SIMULATION` |
| Signature, contrôles transactionnels et protections contre les doublons testés indépendamment | `AUTOMATED_TEST` |
| Cartons explicatifs, diagramme partagé et aperçu de l’infrastructure dans les supports | `STATIC_SCREENSHOT` |
| Réception Meta positive pour P02, statut serveur exact du rejet en direct, égalité binaire du PDF téléchargé en direct, reçus Meta individuels et stock de la base historique du Sandbox | `UNVERIFIED` |
| Mise en production, test vocal sur téléphone, exécution distante de la chaîne et certification réglementaire | `UNVERIFIED` |

## 5. Anomalies et corrections minimales proposées

### Défauts critiques du film

| Référence et fenêtre exacte | Écart constaté | Source correcte et correction proposée après accord |
|---|---|---|
| **C1** · 01:19,033–01:19,333 · images 2371–2379 incluses · 9 images · ST 18 | Sous « P01 envoie son bilan dans WhatsApp » et `bilan-P01.pdf`, seules les bulles « Je Valide le devis 4 » et « Je valide le devis 5 » sont visibles. Le bilan apparaît à l’image 2380. | L’extrait actuel commence trop tôt, à 37,34 s. Dans le même recadrage, l’image source à **37,80 s** montre bien le téléversement P01. Faire débuter l’extrait sur cette image vérifiée, conserver la durée du plan et contrôler sa première image. |
| **C2** · 01:30,033–01:31,700 · images 2701–2750 incluses · 50 images · ST 20 | « Votre commande est confirmée ! », la validation du devis 5 et le refus de ce devis restent lisibles au-dessus du bilan P01. La légende indique déjà une ordonnance à gauche. La réponse PDF n’apparaît qu’à l’image 2751. Le ST 21 commence bien après son apparition. | Conserver le bilan P01 seul pendant l’attente avec un recadrage serré de droite. Passer au cadre large propre dès l’arrivée du PDF et afficher alors la légende de réception. Les vues source à **48,50 s** et **49,10 s** montrent les deux documents sans devis. La seconde sert déjà à la diapositive 8. |

Les images 2370 et 2700 ne montrent pas encore l’incrustation WhatsApp. Elles ne sont pas comptées dans les 59 images. Un contrôle à une image par seconde peut manquer C1. Une comparaison de la seule dernière image de chaque plan manque les deux défauts.

### Autres écarts et limites de présentation

| Référence | Constat | Correction minimale après accord |
|---|---|---|
| M1 · 01:41,000–01:41,367 · images 3030–3040 incluses · ST 23 | Le titre et la légende désignent P02 alors que le nom de fichier visible est encore `bilan-P01.pdf`. P02 apparaît à l’image 3041. | Commencer sur la vue source à **54,00 s**, vérifiée avec P02 en cours de transfert. |
| M2 · 01:41,040–01:45,940 · ST 23 | La formule « Aucune autre ordonnance n’apparaît » porte sur un cadre limité au côté expéditeur. Le film ne permet pas d’y observer une réponse à gauche. | Dire « Le compte de P01 envoie le bilan de P02. Vérifions le résultat dans le journal local. » Garder la preuve du motif dans le plan suivant. |
| M3 · 01:46–01:58 · ST 24–25 et diapositive 10 | La ligne de rejet prouve la discordance d’identité. Le rejeu est une autre entrée du scénario. Une seule tentative est visible, sans affichage du second événement. | Distinguer « Bilan P02 refusé » et « Rejeu de P01 contrôlé en simulation, un envoi au total ». Renvoyer au test des doublons dans les notes. |
| M4 · 02:12–02:17 · ST 28 | Le titre commun « Deux décisions vérifiables dans le même fil » fusionne potentiellement deux contextes. Le médecin donne son accord dans la console. Le dernier écran résume correctement les résultats sur deux lignes. | Préférer « Deux parcours, deux décisions distinctes ». Garder la validation du client dans WhatsApp et l’accord du médecin dans la console. |
| M5 · Diapositive 12 | Le titre « Socle technique » convient à la déduplication commune. Le contrôle du PDF, la réconciliation par le médecin et sa session sont spécifiques au médical. | Identifier la première ligne comme commune et regrouper les trois autres sous « Application au parcours médical ». |
| M6 · 00:10,940, 00:14,040, 00:17,640 et 00:24,040 · ST 3, 4, 5 et 7 | Les textes précèdent respectivement la bulle du devis 3 à 00:11,433, la modification HYD à 00:14,600, le devis 4 à 00:17,933 et la confirmation à 00:25,167. Les légendes de début de plan résument le résultat par anticipation. Aucune confusion de métier ici. | Recaler les annonces de résultat sur l’apparition des bulles, surtout ST 7. Les ST 2 et 6 peuvent commencer sur la saisie visible. |

### Documentation et traces historiques

| Emplacement | Incohérence ou risque de lecture | Traitement recommandé |
|---|---|---|
| [Capture médicale brute](../assets/demo-medical-whatsapp.png), [README ligne 157](../../README.md#L157), [guide de démonstration ligne 135](DEMO_GUIDE.md#L135), [guide médical ligne 51](../exercises/EXERCISE_2_MEDICAL.md#L51) | Le PNG brut comporte en haut un ancien refus de devis. Son bandeau annonce zéro envoi sans fournir la trace serveur. Ce défaut n’est pas présent dans la découpe de la diapositive 10. | Préserver le PNG original, référencer à terme un recadrage médical dédié et présenter le motif comme vérifié localement. |
| [Résumé ligne 55](SUBMISSION_SUMMARY.md#L55), [rapport historique ligne 45](VIDEO_AND_PRESENTATION_FINAL_REPORT.md#L45) | Ces références rattachent la numérotation 1/2 à une répétition Meta. Elle n’est pas celle de l’enregistrement disponible. [L’audit de la source](VIDEO_AUDIT.md#L26) décrit bien 3/4 puis l’essai du 5. | Séparer toute répétition distincte et sa preuve du fil effectivement montré. Réserver 1/2 au scénario de référence et à la simulation du film français. |
| [Résumé lignes 56 et 67](SUBMISSION_SUMMARY.md#L56), [README ligne 149](../../README.md#L149), [audit antérieur ligne 37](FINAL_ACCEPTANCE_AUDIT.md#L37), [audit source ligne 32](VIDEO_AUDIT.md#L32) | Les libellés P01/P02 et les totaux historiques de reçus pourraient suggérer deux livraisons médicales positives. Aucun export fournisseur individualisé n’a été établi pour cette vérification. | Distinguer réception P01 visible, bilan P02 envoyé par P01 et refus local. Les chiffres historiques ne remplacent pas un rapprochement par message. |
| [Guide de démonstration lignes 27–37](DEMO_GUIDE.md#L27) | Le premier exemple concerne 5 m² HYD, 2 pièces, 29,60 € et 12 → 10. Le même guide identifie ensuite le bon parcours de 5 pièces. | Marquer le premier exemple comme variante. Ne pas reprendre ses chiffres pour le film de référence. |
| [Guide lignes 60 et 63](DEMO_GUIDE.md#L60), [architecture ligne 90](../architecture/architecture.md#L90), [exigences ligne 37](../architecture/requirements-analysis.md#L37) | « Autorisation du patient » peut suggérer que P01 donne lui-même l’accord. Les actions et notes du PPTX attribuent correctement la décision au médecin. | Employer « autorisation donnée par le médecin pour ce patient ». |
| [README ligne 162](../../README.md#L162), [ancien storyboard](VIDEO_STORYBOARD.md#L7), [rapport historique ligne 49](VIDEO_AND_PRESENTATION_FINAL_REPORT.md#L49) | Le storyboard de 77,33 s et les anciens numéros de pages ne correspondent pas au film français de 137 s. Les chemins `prescriptions/pdf.py` et `test_prescriptions_flow.py` du rapport historique sont absents. | Identifier les versions et renvoyer à `storage/pdf.py` et `tests/integration/test_medical_workflow.py` pour l’état actuel. |
| [Audit vidéo français précédent](FRENCH_VIDEO_AUDIT.md#L27) | Les résumés des scènes médicales omettent les premières images contaminées. La concordance des deux pistes de sous-titres ne garantit pas leur adéquation à chaque image. | Conserver ce rapport indépendant et ne prononcer un nouveau verdict qu’après examen des bornes des plans corrigés. |

## 6. Décision et conditions de reprise

**La vidéo doit être corrigée avant remise.** Le PowerPoint peut servir de référence pour les vues médicales. Les écarts de la présentation relèvent de la précision des légendes et du périmètre technique. Aucune preuve ne justifie de modifier les règles métier, les PDF fournis ou la numérotation réelle des devis.

Aucune correction n’a été appliquée. Après accord explicite seulement, produire des copies suffixées `_FR_V2` et conserver les versions actuelles. Vérifier les images de début et de fin de chaque extrait, les 28 sous-titres ou leur nouvelle segmentation, les notes et toutes les diapositives. Recontrôler le lien entre chaque document, son patient et sa source. Mettre alors à jour les audits de livraison et comparer les empreintes des originaux.
