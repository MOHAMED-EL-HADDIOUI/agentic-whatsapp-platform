# Analyse des exigences

<a id="phase-1-baseline"></a>
## Base de référence de la Phase 1

Le répertoire initial contenait [AGENTS.md](../../AGENTS.md), l'[énoncé technique](../../TEST%20TECHINIQUE.md) en français et les [quatre PDF fictifs](data-mapping.md). Git ne signalait aucun dépôt dans ce répertoire ni dans ses parents. Il n'existait ni application, ni manifeste de build, ni suite de tests, ni README, ni infrastructure, ni configuration CI à étendre. Conserver ces six entrées en place.

L'énoncé laisse le choix de la pile technique. Les critères d'acceptation suivants traduisent le cahier des charges en résultats observables. Ils constituent des cibles d'implémentation. La Phase 1 couvre uniquement l'inspection et la conception.

## Exigences obligatoires de l'évaluation

### Exercice 1 — PIOLET (Assistant de commande)

| ID | Comportement exigé | Preuve d'acceptation |
| --- | --- | --- |
| O1 | Prendre en charge la voix et le texte en français de la demande initiale jusqu'à la confirmation finale dans une même conversation WhatsApp. | Démontrer un véritable échange WhatsApp sur un numéro professionnel configurable. Changer de modalité sans perdre l'état. |
| O2 | Comprendre les demandes, clarifier les produits ou unités ambigus, consulter le catalogue, calculer les quantités et vérifier le stock. | Demander le format pour une plaque hydrofuge non précisée. Proposer un devis de trois panneaux STD pour 7 m². Refuser les quantités indisponibles. |
| O3 | Retourner un devis, prendre en charge les modifications, invalider le devis précédent et permettre l'annulation. | Demander cinq plaques hydrofuges grand format dans le même fil. Le devis 2 remplace explicitement le devis 1 et affiche HYD, quantité, prix unitaire, total et marche à suivre pour valider, modifier ou annuler. |
| O4 | Effectuer la réservation du stock uniquement après validation du devis explicite sur la version courante. Confirmer la commande sur WhatsApp. | Une confirmation sur un devis périmé n'a aucun effet. Accepter « Je valide le devis 2 » par voix ou texte. Répondre « Votre commande est confirmée ! » une fois la réservation du stock validée. |

<a id="catalogue-and-reference-calculations"></a>
#### Catalogue et calculs de référence

| Référence | Produit | Couverture par plaque | Prix unitaire | Stock initial |
| --- | --- | ---: | ---: | ---: |
| STD | Standard | 3 m² | 9,20 € | 40 |
| HYD | Hydrofuge grand format | 3 m² | 14,80 € | 12 |
| MINI | Hydrofuge compacte | 1,5 m² | 8,90 € | 20 |

Avec le stock initial, le devis 1 totalise **27,60 €** pour trois panneaux STD. Le devis 2 totalise **74,00 €** pour cinq panneaux HYD. Après confirmation, il reste sept HYD disponibles et toujours 40 STD. Ce sont des résultats dérivés attendus. L'exemple demande une réservation du stock, sans traitement de paiement spécifié.

### Exercice 2 — WhatsApp du médecin (Workflow médical)

| ID | Comportement exigé | Preuve d'acceptation |
| --- | --- | --- |
| M1 | Recevoir un bilan biologique PDF et identifier son expéditeur sur le numéro professionnel du médecin. | Exercer les deux cas fictifs fournis sous des identités enregistrées distinctes. |
| M2 | Récupérer uniquement l'ordonnance correspondante, préalablement préparée et couverte par une autorisation du patient délivrée par le médecin. | Vérifier le PDF sortant exact par rapport à la version enrôlée pour ce patient. Les dossiers absents, révoqués, conflictuels ou discordants ne produisent aucun PDF. |
| M3 | Assurer automatiquement la transmission du document d'ordonnance dans la même conversation. Assurer la prévention des doublons et éviter les erreurs de destinataire. | Observer un seul envoi vers l'expéditeur d'origine. Rejouer l'événement et soumettre le fichier à nouveau. Les tests croisés entre patients ne doivent rien envoyer. |
| M4 | Permettre au médecin de modifier le numéro WhatsApp et les ordonnances PDF sans éditer le code source. | Modifier le numéro configuré, remplacer un document et autoriser la nouvelle version via une configuration protégée. Vérifier que les anciennes liaisons ne peuvent plus envoyer. |

Le cahier des charges demande explicitement une démonstration en direct pour l'exercice 1. L'exercice 2 exige une automatisation WhatsApp fonctionnelle, sans imposer de format de démonstration en direct distinct. Utiliser des données fictives pour toutes les preuves.

### Livraison et infrastructure

| ID | Livrable exigé | Critère d'achèvement |
| --- | --- | --- |
| D1 | Lien vers le dépôt GitHub et README | Localiser chaque livrable. Séparer les commandes exécutées et résultats observés des étapes proposées. Inclure les instructions d'installation, de configuration et de démonstration. |
| D2 | Esquisse Google Cloud dans `infra/main.tf` | Écrire du HCL représentatif avec variables de projet, région et image. Définir au moins un service applicatif et une identité d'exécution avec liaison explicite. Des commentaires peuvent expliquer les ressources annexes, rôles et dépendances. |
| D3 | Conception CI/CD basée sur le dépôt réel | Choisir GitHub Actions pour cette phase. Fournir `.github/workflows/ci.yml` ou un YAML équivalent dans le README avec événements, jobs et dépendances. L'alternative GitLab exigerait déclencheurs, étapes, commandes et conditions d'arrêt dans le README. Une seule option est requise. |

L'évaluation demande une esquisse d'infrastructure et une description de pipeline. Un déploiement cloud réel sort du périmètre des preuves demandées.

## Contraintes de conception complémentaires issues de la Phase 1

- Utiliser Python/FastAPI modulaire, des adaptateurs WhatsApp Cloud API partagés, PostgreSQL avec SQLAlchemy, Docker, Terraform Google Cloud et GitHub Actions.
- Abstraire le modèle de langage et la reconnaissance vocale pour l'assistant de commande. Garder déterministes les calculs, l'état des devis, les contrôles de validation du devis et les mises à jour atomiques de stock. Assurer indépendamment la prévention des doublons de messages et d'actions métier.
- Exiger des identités WhatsApp enregistrées et exactement une ordonnance autorisée. Exclure de l'IA tout routage et toute sélection du workflow médical. Protéger les PDF stockés et enregistrer des événements minimaux dans le journal de traçabilité.
- Produire l'[architecture](architecture.md), la présente analyse, l'[audit de correspondance](data-mapping.md) et le [plan d'implémentation](implementation-plan.md). Réserver l'implémentation, le trafic API réel, la publication et les changements d'infrastructure aux travaux ultérieurs.

## Améliorations d'ingénierie recommandées

Utiliser des tests d'intégration PostgreSQL pour les conditions de course, un inbox et un outbox durables, des fournisseurs simulés, un enrôlement restreint des fichiers de test et des transcriptions de démonstration anonymisées. Inclure des cas d'échec dans les preuves de revue. L'évaluation ne fixe ni pourcentage de couverture, ni éditeur de modèle, ni durée de validité de devis, ni région de déploiement.

## Fonctionnalités de production optionnelles et décisions ouvertes

Une interface de gestion, des workers haute disponibilité, la synchronisation catalogue et le support multilingue peuvent attendre. Avant toute utilisation avec de vrais patients, résoudre la vérification et la revérification d'identité, le consentement, l'éligibilité contractuelle, la provenance des documents, la rétention et la gestion d'incidents. Définir qui peut approuver une nouvelle transmission du document et comment gérer plusieurs épisodes de soins. D'ici là, les cas ambigus exigent une revue humaine. La [séquence d'implémentation](implementation-plan.md) cible uniquement des données fictives.
