# Médical — Du bilan à l’ordonnance

Les repères suivent le montage à 30 images par seconde. Les légendes des captures sont distinctes de la voix. Les intervalles se terminent au début du plan suivant.

## 01 · 00:00,000–00:07,833 · Du bilan à l’ordonnance

**Présentation ou synthèse** — Présentation des quatre noms de fichiers fournis, deux par dossier.

> Un médecin a préparé deux ordonnances pour deux patients fictifs. Comment transmettre le bon document quand un bilan arrive sur WhatsApp ?

## 02 · 00:07,833–00:15,567 · Le numéro professionnel

**Simulation locale** — Saisie du contact fictif par Playwright. La valeur de routage Meta reste distincte.

> Dans sa console, le médecin enregistre son numéro professionnel. L’identifiant de routage de Meta reste un réglage distinct.

## 03 · 00:15,567–00:22,500 · Inscrire le patient P01

**Simulation locale** — Saisie dans le formulaire puis détail de l’inscription active.

> Il associe le dossier P01 au numéro du patient. Le serveur pourra ainsi reconnaître l’expéditeur du bilan.

## 04 · 00:22,500–00:29,833 · Déposer l’ordonnance de P01

**Simulation locale** — Sélection du PDF puis attente de la décision du médecin.

> Le médecin choisit le dossier puis dépose le fichier de l’ordonnance. La première version reste en attente de son accord.

## 05 · 00:29,833–00:36,633 · Le médecin autorise la version 1

**Simulation locale** — Dialogue de confirmation, puis état autorisé de P01.

> Avant de confirmer, il vérifie le patient et la version du document. L’autorisation peut ensuite être révoquée.

## 06 · 00:36,633–00:42,933 · P01 transmet son bilan

**Enregistrement WhatsApp Sandbox · images 1134 à 1283** — Téléversement de bilan-P01.pdf, côté expéditeur.

> Voici l’enregistrement WhatsApp de P01. Le patient envoie son bilan au format PDF.

## 07 · 00:42,933–00:50,667 · Reconnaître le numéro de P01

**Simulation locale** — Ligne identity_match du journal local. Reconnaissance du numéro avant récupération du fichier.

> Reprenons le traitement en simulation locale. Le serveur vérifie d’abord que le numéro correspond à une inscription active.

## 08 · 00:50,667–00:58,600 · Contrôler le bilan reçu

**Simulation locale** — Contrôle du bilan local et correspondance du dossier.

> Il récupère ensuite le bilan et contrôle le fichier. L’identifiant lu dans le document doit correspondre au dossier de l’expéditeur.

## 09 · 00:58,600–01:05,967 · Retrouver l’ordonnance autorisée

**Simulation locale** — Vue des autorisations pour P01. Contrôle de doublon dans le traitement.

> Le service recherche l’ordonnance autorisée de P01. Il vérifie aussi que ce bilan n’a pas déjà déclenché un envoi.

## 10 · 01:05,967–01:14,067 · La réponse arrive dans le même fil

**Enregistrement WhatsApp Sandbox · images 1455 à 1473** — Le bilan à droite et la réponse prescription.pdf à gauche figurent dans le même fil.

> Retour dans la conversation WhatsApp. À droite, le bilan envoyé. À gauche, la réponse avec l’ordonnance.

## 11 · 01:14,067–01:21,000 · Le document reçu appartient à P01

**Enregistrement WhatsApp Sandbox · images 1512 à 1574** — Le titre du PDF ouvert confirme P01. Aucun résultat médical narré.

> Le fichier reçu porte un nom générique. Une fois ouvert, le document indique bien le patient P01.

## 12 · 01:21,000–01:26,900 · Suivre la tentative d’envoi

**Simulation locale** — Une tentative du transport local, état SENT.

> Le journal local indique une tentative d’envoi. Ce statut décrit uniquement la simulation.

## 13 · 01:26,900–01:34,133 · Une autorisation distincte pour P02

**Simulation locale** — Trois détails de la console pour P02. Choix du fichier, dialogue, autorisation.

> Pour P02, le médecin sélectionne un autre dossier. Il dépose et autorise l’ordonnance de ce deuxième patient.

## 14 · 01:34,133–01:41,800 · Deux patients, deux destinataires

**Simulation locale** — Vue des deux livraisons locales. Vérification par destinataire et empreinte.

> Le bilan de P02 déclenche un deuxième envoi local. Le destinataire et l’empreinte du fichier correspondent à son dossier.

## 15 · 01:41,800–01:48,133 · Un bilan envoyé depuis le mauvais compte

**Simulation locale** — Bilan de P02 présenté depuis P01. Lecture du motif de discordance.

> Que se passe-t-il si le premier patient envoie le bilan du second ? Le contrôle d’identité bloque la transmission.

## 16 · 01:48,133–01:54,367 · Un deuxième message, le même bilan

**Simulation locale** — Même bilan, nouvel identifiant de message. Lecture du motif de suppression.

> Un nouveau message contient le même bilan que le premier. Le service reconnaît le doublon et ne renvoie rien.

## 17 · 01:54,367–02:01,000 · Un expéditeur sans dossier

**Simulation locale** — Numéro absent des inscriptions. Rejet avant accès au média.

> Si le numéro est inconnu, le traitement s’arrête avant le téléchargement. Aucune ordonnance n’est transmise.

## 18 · 02:01,000–02:07,333 · Le médecin n’a pas encore autorisé l’envoi

**Test automatisé** — Résumé du test d’intégration sur autorisation en attente. Zéro livraison.

> Ce test vérifie le cas d’une ordonnance en attente. Le médecin doit donner son accord avant tout envoi.

## 19 · 02:07,333–02:16,267 · Les contrôles avant la transmission

**Présentation ou synthèse** — Schéma déterministe. Réception, contrôle du dossier, stockage privé et envoi.

> Le serveur vérifie la signature, l’expéditeur et le PDF. Il consulte le stockage privé et contrôle l’autorisation juste avant l’envoi.

## 20 · 02:16,267–02:23,633 · Un historique pour chaque décision

**Présentation ou synthèse** — Récapitulatif de deux envois simulés dans le journal local.

> Chaque décision laisse une trace dans le journal. Les deux dossiers restent séparés, sans recours à une intelligence artificielle.
