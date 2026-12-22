# PIOLET — Du chantier à la réservation

Les repères suivent le montage à 30 images par seconde. Les légendes des captures sont distinctes de la voix. Les intervalles se terminent au début du plan suivant.

## 01 · 00:00,000–00:08,167 · PIOLET

**Présentation ou synthèse** — Illustration de chantier créée pour le film. Le téléphone reste vu de dos.

> PIOLET automatise la prise de commandes de matériaux de construction grâce à un assistant intelligent accessible directement sur WhatsApp.

## 02 · 00:08,167–00:12,133 · La demande du chef de chantier

**Simulation locale** — Lecture de la note de synthèse, forme d’onde tirée de voice.ogg.

> Il me faut sept mètres carrés de plaques standard.

## 03 · 00:12,133–00:19,833 · Du message vocal au texte

**Simulation locale** — Sortie de LocalSpeech, modèle français local sur processeur.

> Cette note vocale de démonstration arrive sur le serveur local. Le modèle de reconnaissance vocale la transcrit en français.

## 04 · 00:19,833–00:26,800 · Une référence pour chaque format

**Simulation locale** — Catalogue initial et disponibilité STD. Mise en évidence de la ligne sélectionnée.

> Le catalogue associe la demande à la référence standard. Il reste quarante plaques de trois mètres carrés chacune.

## 05 · 00:26,800–00:33,667 · Combien de plaques pour 7 m² ?

**Simulation locale** — Calcul déterministe. 7 m² demandés, 3 plaques de 3 m², couverture de 9 m².

> Sept divisé par trois, arrondi à l’entier supérieur, donne trois plaques. Elles couvrent neuf mètres carrés.

## 06 · 00:33,667–00:41,267 · Le premier devis

**Simulation locale** — Résultat du premier tour local résumé à partir de la réponse de PIOLET.

> À neuf euros vingt la plaque, le premier devis atteint vingt-sept euros soixante. À ce stade, le stock reste disponible.

## 07 · 00:41,267–00:44,933 · Le client change de matériau

**Simulation locale** — Entrée textuelle de la seconde requête. Le client demande cinq pièces.

> Non, finalement cinq plaques hydrofuges grand format.

## 08 · 00:44,933–00:52,367 · Cinq pièces, pas cinq mètres carrés

**Simulation locale** — Catalogue HYD et distinction entre pièces et surface.

> Le client précise une quantité de pièces, et non une surface. Le catalogue indique douze plaques hydrofuges disponibles.

## 09 · 00:52,367–00:59,833 · Le devis 2 remplace le devis 1

**Simulation locale** — Lecture des états PostgreSQL après modification. Prix et disponibilité.

> Le premier devis devient caduc. Le deuxième propose cinq plaques à quatorze euros quatre-vingts, soit soixante-quatorze euros.

## 10 · 00:59,833–01:06,700 · Les choix du client

**Simulation locale** — Réponse complète du service local, options et formulation de validation.

> La réponse précise comment valider le devis numéro deux. Le client peut encore modifier sa demande ou l’annuler.

## 11 · 01:06,700–01:12,967 · L’ancien devis est refusé

**Simulation locale** — Validation du devis caduc. Réponse exacte, aucune réservation.

> Essayons de valider l’ancien devis. Le service refuse cette demande et ne réserve aucune plaque.

## 12 · 01:12,967–01:16,500 · La confirmation du client

**Simulation locale** — Message texte du client, lu à voix haute.

> Je valide le devis deux.

## 13 · 01:16,500–01:25,000 · Une seule transaction

**Simulation locale** — Contrôle du devis et transaction de réservation. Une ligne de réservation.

> Le serveur vérifie le numéro du devis actif et verrouille le stock. Il enregistre la commande et réserve cinq plaques dans la même transaction.

## 14 · 01:25,000–01:31,300 · La commande est enregistrée

**Simulation locale** — Réponse du service et identifiant de commande affichés séparément.

> Il reste sept plaques hydrofuges. Voici la confirmation exacte et la référence enregistrée en base.

## 15 · 01:31,300–01:39,933 · La demande dans le fil WhatsApp

**Enregistrement WhatsApp Sandbox · images 126 à 356** — Fil préexistant, demande écrite de STD et devis 3.

> Passons au véritable enregistrement WhatsApp. Le fil a déjà servi. La demande initiale produit donc le devis numéro trois.

## 16 · 01:39,933–01:48,500 · Le client choisit le grand format

**Enregistrement WhatsApp Sandbox · images 417 à 599** — Demande HYD puis devis 4, montant de 74,00 €.

> Le client passe à cinq plaques hydrofuges grand format. Le devis numéro quatre remplace le troisième, pour le même total de soixante-quatorze euros.

## 17 · 01:48,500–01:54,933 · La confirmation dans le même fil

**Enregistrement WhatsApp Sandbox · images 638 à 802** — Validation explicite du devis 4 puis confirmation dans le fil.

> Le client valide explicitement le devis numéro quatre. La confirmation arrive dans la même conversation.

## 18 · 01:54,933–02:02,233 · Du message à la réponse

**Présentation ou synthèse** — Schéma du webhook, de la file, de l’interprétation et de la réponse.

> Le serveur vérifie la signature de chaque message et le place en file. La reconnaissance vocale aide à comprendre la demande.

## 19 · 02:02,233–02:10,567 · La réservation dépend du devis actif

**Présentation ou synthèse** — Rappel du seul devis confirmé et du solde de sept plaques en local.

> Le catalogue fixe les prix et PostgreSQL protège le stock. Seule la validation du devis actif déclenche la réservation.
