# Audit vidéo • Les deux exercices WhatsApp (Archive historique V1)

> [!NOTE]
> **Archive historique :** ce rapport documente la révision vidéo unifiée V1 (2 min 17 s). Pour l’état final validé, consulter [VIDEO_AUDIT_FR_V2.md](VIDEO_AUDIT_FR_V2.md) (`PASS`), [DEMONSTRATION_CONSISTENCY_AUDIT.md](DEMONSTRATION_CONSISTENCY_AUDIT.md) et le rapport des deux démonstrations vidéo françaises indépendantes [demo/DEMO-REPORT.md](../../demo/DEMO-REPORT.md).

**22 décembre 2026** · [Énoncé](../../TEST%20TECHINIQUE.md) · [Présentation](FRENCH_PRESENTATION_AUDIT.md) · [Localisation](FRENCH_LOCALIZATION_REPORT.md)

Le film de 2 min 17 s associe deux sources distinctes. L’enregistrement du Sandbox Meta établit les échanges avec WhatsApp. Une exécution locale de l’application établit les transitions de stock, les décisions du médecin et le journal du traitement. Aucun message externe n’a été envoyé lors de cette révision.

## Diagnostic avant montage

La version française précédente durait 77,33 s et comportait 11 sous-titres. L’examen du montage et de la source de 65,67 s a confirmé la présence des deux conversations. Le texte regroupait toutefois plusieurs décisions dans un seul sous-titre. L’image montrait les devis 3 et 4 sans rapprochement explicite avec les devis 1 et 2. Le stock figurait dans une annotation. Les captures de la console arrivaient après la réception du PDF, sans parcours complet d’inscription ni lecture du journal.

Le montage actuel conserve les messages de la source `predylics-whatsapp-demo.mp4`. Des recadrages excluent le numéro de test et les anciens bandeaux. Des arrêts sur image laissent le temps de lire les réponses. Les deux captures intégrées à l’ancienne diapositive 12 ont les mêmes empreintes SHA-256 que les PNG [PIOLET](../assets/demo-piolet-whatsapp.png) et [médical](../assets/demo-medical-whatsapp.png) du dépôt.

## Repères de lecture

| Temps | Preuve | Observation |
| --- | --- | --- |
| 00:00–00:06 | Introduction | Les deux parcours et le caractère fictif des données sont annoncés. |
| 00:06–00:14 | Sandbox Meta | Le client demande 7 m² STD. Deux plaques couvriraient 6 m². Trois plaques de 3 m² à 9,20 € donnent 27,60 €. |
| 00:14–00:21 | Sandbox Meta | Cinq plaques HYD grand format à 14,80 € donnent 74,00 €. Le devis 4 remplace le 3 dans ce fil existant. |
| 00:21–00:27 | Sandbox Meta | Le client valide explicitement le devis 4. PIOLET confirme dans le même fil. |
| 00:27–00:39 | Simulation locale | Un nouveau fil produit les devis 1 et 2 aux mêmes prix. Le second rend le premier caduc. |
| 00:39–00:45 | Simulation locale | La tentative de validation du devis 1 échoue. Il reste 12 HYD et aucune réservation. |
| 00:45–00:51 | Simulation locale | « Je valide le devis 2 » entraîne une réservation, le passage de 12 à 7 HYD et la réponse « Votre commande est confirmée ! » |
| 00:51–00:55 | Transition | Le médecin prépare le document du patient fictif P01. |
| 00:55–01:05 | Console locale | Le contact du médecin, l’identifiant Meta et le numéro du patient sont distincts. Le médecin inscrit P01. |
| 01:05–01:19 | Console locale | Sélection de P01 et de `ordonnance-P01.pdf`, accord explicite pour la version 1, puis état autorisé et révocable. |
| 01:19–01:24 | Sandbox Meta | P01 transmet `bilan-P01.pdf` par WhatsApp. |
| 01:24–01:30 | Journal local | Lecture de bas en haut. Accord du médecin, expéditeur reconnu, bilan accepté et traitement mis en file. |
| 01:30–01:41 | Sandbox Meta | `prescription.pdf` arrive dans le fil du bilan. L’ouverture du PDF révèle l’identifiant P01. |
| 01:41–01:46 | Sandbox Meta | Le même compte envoie `bilan-P02.pdf`. L’absence de réponse visible ne suffit pas à établir un rejet. |
| 01:46–01:58 | Console locale | Le journal indique `patient_identifier_mismatch`. Le suivi affiche une tentative et un seul envoi simulé pour P01. |
| 01:58–02:12 | Architecture et tests | Signature, traitement transactionnel, contrôle du PDF sans IA, envoi incertain, Terraform et périmètre des tests. |
| 02:12–02:17 | Conclusion | Rappel des résultats et des limites de la démonstration. |

## Contrôle des preuves

- **Commandes.** L’exécution locale passe par le point d’entrée signé, le traitement métier et le transport de test de [test_piolet.py](../../tests/integration/test_piolet.py). Les réponses affichées proviennent du programme. Les lectures PostgreSQL après les quatre messages donnent respectivement 12, 12, 12 et 7 plaques disponibles, avec 0, 0, 0 puis 1 réservation. Les derniers états sont `superseded` et `confirmed`. Ces mesures ne proviennent pas de la base de la répétition Meta.
- **Ordonnances.** Le navigateur a utilisé la vraie console FastAPI sur une instance de test. Le traitement local reçoit successivement un bilan P01, le même message P01 puis le bilan P02 depuis le compte de P01. Le transport `RecordingDocumentTransport` enregistre respectivement 1, 1 et 1 envoi cumulé. Le destinataire du seul envoi correspond à l’expéditeur inscrit. L’empreinte SHA-256 correspond au PDF fictif de P01. Le [test des deux paires](../../tests/integration/test_medical_workflow.py) couvre aussi P02 autorisé et un expéditeur inconnu.
- **Portée du statut.** Le journal local montre `MATCHED`, `ACCEPTED`, puis `SENT` pour le parcours valide et `REJECTED` pour le bilan discordant. Le statut local reflète la remise au transport simulé. Seules les images de réception et d’ouverture du PDF attestent ici le résultat côté WhatsApp. Aucun accusé fournisseur individuel n’est attribué à ce journal.
- **Confidentialité.** Les seuls documents utilisés sont les jeux fictifs fournis. Les coordonnées dans la console sont des valeurs de test ou des exemples de saisie. Les captures ne montrent aucune valeur de secret, aucun jeton de session ni aucun dossier réel.

## Vérification finale

Fichiers dans `.local/deliverables/` hors Git.

| Fichier | Contrôle |
| --- | --- |
| `predylics-technical-demo-final-FR.mp4` | H.264, 1 920 × 1 080, 30 images/s, 4 110 images décodées, 137 s. Montage sans voix ni son comme les sources. |
| `predylics-technical-demo-final-FR.srt` | 28 sous-titres UTF-8. La réextraction de la piste `mov_text` française par défaut donne les mêmes textes et les mêmes minutages. |

Décodage intégral avec FFmpeg et inspection visuelle du début à la fin par planches à une image par seconde, sous-titres affichés. Les 24 plans ont été examinés. Les sous-titres sont sélectionnables. L’affichage exact dépend du lecteur.

La suite locale a donné **257 réussites et un test ignoré**. Aucun essai téléphonique vocal, nouvel appel Meta, déploiement Google Cloud ou contrôle de conformité en production n’a été effectué pour ce montage.
