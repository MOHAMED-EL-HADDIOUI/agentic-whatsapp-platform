## TEST TECHINIQUE

Poste: Software Engineer & Agentic AI Engineer

Stack technique: Libre

Ce test comporte deux exercices.

Indication pour préparer la livraison des deux exercices :

- Remettre un lien GitHub Envoyez le lien du dépôt GitHub contenant l’exercice. Dans le README, indiquez où trouver chaque livrable et distinguez les commandes testées des étapes proposées.

- Esquisser les ressources Google Cloud avec Terraform : Dans infra/main.tf, écrivez quelques blocs HCL représentatifs de votre architecture. Paramétrez le projet, la région et l’image. Montrez au minimum un service applicatif et son identité d’exécution, avec le lien entre les deux. Les autres ressources peuvent être décrites en commentaires, avec leur rôle et leurs dépendances.

- Décrire un pipeline CI/CD au choix Option GitLab CI/CD. Dans le README, détaillez les étapes, commandes, déclencheurs et conditions d’arrêt que vous mettriez dans .gitlab-ci.yml.

Option GitHub Actions. Fournissez un exemple de .github/workflows/ci.yml, éventuellement dans un bloc YAML du README pour éviter son exécution. Indiquez les

événements, les tâches et leurs dépendances.

Dans les deux cas, partez de votre repository réel

## Exercice 1

## Contexte

Le candidat doit développer un assistant IA pour aider à la prise des commandes pour l’entreprise « PIOLET » qui vends du matériel pour la construction.

Un chef de chantier commande des matériaux depuis son chantier à l’entreprise « PIOLET ». Du premier message vocal ou textuel à la confirmation de commande, tous les échanges client ont lieu dans le même fil WhatsApp. L'assistant doit comprendre les demandes, gérer les ambiguïtés, interroger un catalogue, calculer les quantités nécessaires, vérifier les stocks et

effectuer une réservation après confirmation.

## Le parcours que vous allez essayer

Le client envoie une note vocale ou un message sur WhatsApp. « Il me faut sept mètres carrés de plaques standard. » Vous lui répondez en lui adressant un devis sur WhatsApp. Il écrit ou laisse une note vocale ensuite « Non, finalement cinq plaques hydrofuges grand format ». Le premier devis devient caduc. Il reçoit une nouvelle réponse par exemple ceci :

Devis 2 • Remplace le devis 1. Plaque hydrofuge grand format (HYD), 5 pièces à 14,80 € chacune. Total à payer 74,00 €. Pour commander, écrivez ou dites « Je valide le devis 2 ». Vous pouvez aussi modifier la demande ou répondre « Annuler ».


Le client valide ensuite le devis et passe commande.

Il reçoit « Votre commande est confirmée ! »

## Catalogue initial et calcul

Référence Produit Surface Prix Stock

STD Standard 3 m² 9,20 € 40

HYD Hydrofuge grand format 3 m² 14,80 € 12

MINI Hydrofuge compacte 1,5 m² 8,90 € 20

Ce que vous nous remettrez : Une démonstration WhatsApp réelle avec un numéro configurable

## Exercice 2

## Contexte

Un médecin dispose d'un numéro WhatsApp professionnel et de plusieurs ordonnances au format PDF.

Il souhaite automatiser la réception des résultats d'analyses de ses patients et la transmission des ordonnances qu'il a préalablement préparées et autorisées pour chaque patient.

## Objectif

Développer une solution permettant de :

- 1. Recevoir un résultat d'analyse au format PDF sur WhatsApp.

- 2. Identifier l'expéditeur du message.

- 3. Retrouver l'ordonnance correspondante préalablement autorisée par le médecin.

- 4. Envoyer automatiquement le PDF au patient dans la même conversation WhatsApp.

- 5. Éviter les envois multiples et les erreurs de destinataire.

Configuration : Le médecin doit pouvoir modifier les éléments suivants sans intervenir dans le code source.

| Paramètre |   | Configurable |   |
| --- | --- | --- | --- |
| Numéro WhatsApp du médecin |   | Oui |   |
| Ordonnances PDF |   | Oui |   |

## Éléments fournis au candidat

- Deux résultats d'analyses fictifs au format PDF.

- Deux ordonnances fictives au format PDF.
