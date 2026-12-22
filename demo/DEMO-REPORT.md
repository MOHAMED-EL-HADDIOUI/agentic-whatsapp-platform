# Deux démonstrations WhatsApp en français

| Film (remis séparément, hors Git) | Durée | Scénario détaillé | Sous-titres (hors Git) |
|---|---:|---|---|
| Exercice 1 · PIOLET (`ex1-piolet-order-assistant.mp4`) | 02:10,567 | [19 plans](scripts/ex1-storyboard.md) | 35 blocs (`ex1-fr.srt`) |
| Exercice 2 · Médical (`ex2-medical-document-assistant.mp4`) | 02:23,633 | [20 plans](scripts/ex2-storyboard.md) | 40 blocs (`ex2-fr.srt`) |

Les fichiers MP4 (`demo/videos/ex1-piolet-order-assistant.mp4`, `demo/videos/ex2-medical-document-assistant.mp4`), sous-titres SRT (`demo/subtitles/`) et captures/artefacts de montage (`demo/screenshots/`, `demo/assets/`) sont **exclus de Git et remis séparément**. Les sous-titres sont incrustés pour rester visibles sur tous les lecteurs. Les fichiers SRT sont fournis séparément pour réutilisation.

## Ce que les films démontrent

**Les bandeaux distinguent les sources.** « WhatsApp / Enregistrement Sandbox » signale un extrait de la session Meta précédemment enregistrée. « SIMULATION — environnement de démonstration » désigne une exécution locale du code applicatif avec un transport de test. Les tableaux PIOLET restituent les données de cette exécution. « TEST AUTOMATISÉ » identifie un résultat de test. Les schémas d’architecture expliquent les modules présents dans le dépôt.

### Exercice 1 · PIOLET

Dans le fil local neuf, le client énonce son besoin. Le fichier Ogg/Opus local (`demo/assets/voice.ogg`, hors Git) est une voix de synthèse. Le modèle français local de `LocalSpeech` a transcrit « Il me faut 7 mètres carrés de plaques standard. » Le pilote de test a fourni cette vraie fonction de transcription à la place du dictionnaire de réponses de la classe de test `Chat`. L’audio est préparé localement. Son acheminement réseau par Meta reste simulé.

| Étape | Observation |
|---|---|
| STD | 7 m² divisés par 3 m², arrondis à 3 plaques. Surface couverte de 9 m². Devis 1 de 3 × 9,20 € = **27,60 €**. Stock initial STD de 40. |
| HYD | 5 pièces grand format à 14,80 € donnent **74,00 €**. Le devis 1 devient `superseded`, le devis 2 est `open`. Les 12 pièces restent disponibles. |
| Validation du devis 1 | Refus du service, aucune réservation. |
| Validation du devis 2 | Devis 2 `confirmed`, une seule réservation. Le stock HYD passe de 12 à **7**. La transaction enregistre la commande. |
| Confirmation | Le service répond « Votre commande est confirmée ! ». La référence affichée séparément est l’UUID lu en base. L’exemple `CMD-2026-001` ne figure pas dans la réponse de cette implémentation. |

Les réponses brutes enregistrées localement (`demo/assets/ex1-reponses.json`, hors Git) contiennent d’abord la transcription, puis chaque entrée, la réponse, les états de devis, le stock HYD, le nombre de réservations et l’identifiant de commande. Le libellé d’annulation vient du service. Les textes de modification et de validation sont lus à voix haute. Le premier message est la seule note vocale du scénario.

La seconde partie du film montre la demande **écrite** dans l’ancien fil WhatsApp. Ce fil utilise les **devis 3 et 4**, conservés tels quels. Le stock est vérifié en local. Aucune superposition ne renumérote le contenu des messages.

### Exercice 2 · Médical

La session Chrome pilotée par Playwright ouvre la vraie console `/doctor`. Elle enregistre le contact fictif, inscrit les deux patients, dépose chacun des PDF et recueille les deux autorisations. Le réglage du numéro de contact professionnel est distinct de l’identifiant de routage Meta. Aucun routage de production n’a été modifié.

| Contrôle | Preuve et résultat |
|---|---|
| P01 | L’enregistrement montre `bilan-P01.pdf`, le retour de `prescription.pdf` dans le même fil et le document ouvert portant P01. Le fichier local associé est `ordonnance-P01.pdf`. |
| P02 | La console affiche l’accord distinct pour P02. En simulation, `bilan-P02.pdf` conduit à l’envoi de `ordonnance-P02.pdf` au deuxième numéro fictif. Aucun retour réel de Meta n’est revendiqué pour P02. |
| Destinataires | Pour les deux envois, le pilote compare le numéro du destinataire à celui de l’expéditeur inscrit et l’empreinte SHA-256 du PDF transmis à celle de l’ordonnance attendue. Les deux comparaisons par dossier réussissent. |
| Mauvais dossier | Le compte P01 soumet le bilan de P02. Le journal indique `patient_identifier_mismatch`. |
| Doublon | Le bilan de P01 revient sous un autre identifiant de message. Le journal indique `duplicate_report_receipt`. |
| Inconnu | Le journal indique `unregistered_sender`. Le test dédié vérifie l’absence de téléchargement. |
| Autorisation en attente | Le [test d’intégration](../tests/integration/test_medical_workflow.py#L367) vérifie `authorization_pending` et zéro livraison créée. Cette scène résume le test. |

Les quatre fichiers ont été ouverts et leurs identifiants vérifiés. Les contrôles locaux (`demo/assets/ex2-controles.json`, hors Git) reprennent les empreintes et les événements observés. Le compteur des livraisons locales évolue de 1 à 2 puis reste à 2 sur les trois soumissions rejetées ou supprimées. Le film regroupe ces cas par risque. Les horodatages des captures restent ceux de l’exécution. Le statut `SENT` du transport local ne prouve aucune réception réseau. Les fichiers de démonstration sont fictifs.

## Réalisation et reproduction locale

L’audit préalable a porté sur [l’énoncé](../TEST%20TECHINIQUE.md), le [README](../README.md), les [commandes](../docs/exercises/EXERCISE_1_PIOLET.md), les [ordonnances](../docs/exercises/EXERCISE_2_MEDICAL.md), la configuration, les routes FastAPI, le client WhatsApp, la console, les traitements, les tests et les quatre documents. Les paramètres WhatsApp existent localement. Leur validité auprès de Meta n’a pas été vérifiée. Aucun message n’a été envoyé à un tiers.

Le service partage la vérification des notifications signées, la file de réception et PostgreSQL 17. La branche PIOLET utilise la transcription et les règles du catalogue. Le fournisseur de modèle de langage facultatif n’a pas été invoqué. Le parcours médical utilise des règles déterministes. La vérification de l’inscription précède la récupération du bilan. Le stockage est privé et local pour cet essai. Le téléchargement distant par le client Cloud API n’est pas filmé. Les contrôles d’autorisation, de non-duplication et de destinataire sont réévalués avant l’envoi.

### Commandes réellement exécutées depuis la racine

```powershell
.venv/Scripts/python.exe -B .local/duo/isolated.py
.venv/Scripts/python.exe -B .local/duo/isolated.py capture.py
python -X utf8 .local/duo/tts.py
python -X utf8 .local/duo/audio.py
python -X utf8 .local/duo/boards.py
python -X utf8 .local/duo/render.py
python -X utf8 .local/duo/fixed.py
python -X utf8 .local/duo/master.py
python -X utf8 .local/duo/story.py
```

Les utilitaires de production et leurs intermédiaires sont dans `.local/duo/`, hors Git. Ces commandes documentent cette session sur le poste de production vidéo. Les deux MP4 se lisent indépendamment de ces outils. Les numéros de test et le catalogue sont fixes. Les UUID, les ports éphémères et les dates sont générés à chaque exécution.

Le pilote crée un cluster PostgreSQL temporaire sur la boucle locale et configure `PREDYLICS_TEST_URL` et `WHATSAPP_LIVE_TESTS=false`. Il lance la suite avec `python -m pytest -p no:cacheprovider -q -rs`. Pour l’enregistrement, il appelle `create_app`, initialise le catalogue, crée le médecin fictif et lance Uvicorn sur `127.0.0.1` avec port dynamique. Les messages de test passent par `POST /webhooks/whatsapp` signé via le client ASGI, puis par les fonctions de traitement et d’envoi applicatives. Le lanceur arrête PostgreSQL en fin de session. Aucun mot de passe, jeton ou numéro privé ne figure dans les livrables.

Pour un lancement manuel sur une base **déjà configurée pour la démonstration**, le dépôt documente également les commandes suivantes. Le pilote les remplace par des appels Python dans cette session.

```powershell
python -m predylics.orders.seed
uvicorn main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
python -m predylics.worker --once
```

Les captures sources (`demo/screenshots/`, hors Git) proviennent de Playwright et de l’enregistrement local `.local/deliverables/predylics-whatsapp-demo.mp4`. Les extraits Sandbox reprennent les images 126–356, 417–599 et 638–802 pour PIOLET, puis 1134–1283, 1455–1473 et 1512–1574 pour P01. Le montage recadre les zones utiles et maintient certaines images pour la lecture. Les plans de la console combinent enregistrement vidéo et agrandissements de captures. L’illustration du chantier a été générée pour l’introduction. Les voix françaises sont synthétiques (Denise et Henri via Edge TTS). La musique instrumentale a été composée par synthèse pour les deux films. Le rendu et le mixage utilisent Python et FFmpeg.

## Validation

**257 tests réussis et 1 ignoré** (journal local `demo/assets/pytest.log`, hors Git) en 51,87 s. Le seul test ignoré est le [test facultatif d’envoi direct](../tests/whatsapp/test_live_smoke.py#L20). Les [tests de commande](../tests/integration/test_piolet.py#L115) et les [tests des deux patients](../tests/integration/test_medical_workflow.py#L170) couvrent notamment l’invalidation de devis, l’identité, les croisements et les rejouements.

### Contrôle des deux MP4

| Mesure | PIOLET | Médical |
|---|---:|---:|
| Vidéo H.264, 1920 × 1080, 16:9, 30 i/s | 3 917 images | 4 309 images |
| Audio AAC stéréo à 48 kHz | −16,6 LUFS | −16,6 LUFS |
| Crête vraie | −3,0 dBTP | −2,7 dBTP |
| Écart de durée audio et vidéo | < 1 ms | < 1 ms |
| Blocs SRT et présence du texte à l’écran | 35 sur 35 | 40 sur 40 |
| Images des extraits Sandbox comparées à la source | 709 | 640 |
| Erreur de décodage ou plage noire détectée | 0 | 0 |

Le premier rendu de contrôle présentait une superposition de titres sur certaines cartes. Le fond et les éléments animés ont été séparés puis réencodés avant publication. Les résultats ci-dessus portent sur les montages corrigés.

Les films ont été décodés intégralement avec FFmpeg et examinés visuellement sur planches chronologiques, à raison d’une image par seconde, avec une vue dédiée de chacun des 39 plans. Chaque extrait WhatsApp a été comparé image par image à son recadrage source, arrêts sur image compris. Après réduction à 320 × 110 en niveaux de gris, la plus forte erreur absolue moyenne sur une image est inférieure à 0,51 sur 255. Aucun échange commercial n’apparaît dans le film médical. Aucun dossier patient n’apparaît dans PIOLET.

Les horaires SRT sont calculés à partir des segments de voix. Le contrôle a vérifié leur ordre, l’absence de chevauchements et la présence du texte dans la bande réservée. La corrélation entre l’enveloppe audio finale et celle du mixage avant compression dépasse 0,9999 sur les deux films, par fenêtres de 10 ms. Le contrôle sonore est instrumental. Il ne remplace pas une écoute humaine de la diction.

### Empreintes SHA-256

- PIOLET · `75c901ddf9df7d3616ff019d49b69c2f5d8af469d1b74537d1391aa20ef24984`
- Médical · `2a76772099449fbecf85978ffd7d9b8d05712f2daa21349e35f71dc417bf0cd3`
