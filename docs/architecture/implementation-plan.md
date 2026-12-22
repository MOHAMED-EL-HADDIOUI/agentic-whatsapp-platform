# Séquence d'implémentation — Phase 2

**Statut.** Travaux proposés uniquement. La Phase 1 a inspecté les fichiers d'origine et préparé les documents de conception. Aucun test applicatif, appel fournisseur, exécution de pipeline, déploiement ni exécution Terraform n'est revendiqué.

Utiliser les [identifiants d'exigences](requirements-analysis.md) pour l'acceptation et l'[architecture](architecture.md) pour les frontières entre modules. Achever chaque étape et ses vérifications avant d'en dépendre.

## Ordre de construction

| Étape | Changement | Vérification de sortie |
| ---: | --- | --- |
| 1 | Préserver les fichiers racine. Ajouter l'empaquetage Python, les dépendances épinglées, pytest, Ruff, les règles d'exclusion, une configuration d'exemple et un journal de commandes dans le README. | Un environnement vierge importe le paquet. Vérifier que données locales, identifiants, PDF temporaires et fichiers d'état restent hors de Git et des builds d'image. |
| 2 | Créer les points d'entrée FastAPI et worker, la configuration validée, le Dockerfile et les services Compose pour l'API, le worker et PostgreSQL. Utiliser par défaut des fournisseurs simulés. | Démarrer localement, vérifier la disponibilité et rejeter tout routage ambigu de numéro. L'absence d'identifiant réel ne doit jamais autoriser d'envoi réseau. |
| 3 | Ajouter les sessions SQLAlchemy et migrations pour inbox, outbox, journal de traçabilité, conversations, catalogue, devis, réservations, inscriptions, bilans, autorisations et transmissions. Initialiser le catalogue une fois. | Migrer une base PostgreSQL vide. Vérifier contraintes et annulation transactionnelle. Répéter l'initialisation sans réinitialiser le stock. |
| 4 | Implémenter la vérification du défi webhook, le contrôle de signature, la normalisation de lots, l'isolation de routes, la prévention des doublons inbox, les baux worker, l'outbox et un transport enregistreur. | Rejeter les mauvaises signatures. Rejouer un lot mixte avec messages et statuts dupliqués. Simuler un redémarrage worker, une réponse d'envoi perdue et une panne DB. |
| 5 | Implémenter les calculs déterministes PIOLET, la clarification, le remplacement de devis, l'annulation et la validation du devis avec des requêtes typées. | Couvrir O2–O4 avec le parcours de référence, quantités invalides, arrondi MINI, prix modifiés, stock insuffisant, confirmations concurrentes et réservations du stock en concurrence. |
| 6 | Ajouter des fournisseurs interchangeables d'intention et de parole. Relier voix et texte à une même machine à états de commande. Produire des réponses en français. | Couvrir O1 hors ligne avec audio et texte simulés. Tester parole incertaine, sortie de modèle malformée, négation, confirmations périmées et pannes fournisseurs. Confirmer que l'IA ne peut pas modifier le stock. |
| 7 | Implémenter le stockage privé, la validation PDF bornée et les commandes de configuration réservées au médecin. Enrôler les [fichiers de test inspectés](data-mapping.md) avec des identités synthétiques et des autorisations du patient explicites. | Vérifier M4 sans édition du code source. Tester discordance d'empreinte, fichiers invalides, autorisation révoquée et remplacement de version. Un import frais n'accorde aucun accès. |
| 8 | Relier le gestionnaire du workflow médical à l'inbox et à l'outbox. Imposer les contrôles d'expéditeur, bilan, autorisation du patient et transmission du document. | Couvrir M1–M3 avec les deux paires positives et les deux paires inversées. Tester expéditeurs inconnus, autorisations multiples, rejeu sous nouvel ID, workers concurrents et révocation en file. Vérifier zéro appel IA médical. |
| 9 | Implémenter l'adaptateur WhatsApp Cloud API derrière les interfaces testées. Ajouter récupération média, téléversement, réponses dans le même fil et réconciliation de statuts. | Utiliser HTTP simulé pour vérifier destination, octets PDF, masquage de jetons, nouvelles tentatives sûres et issues ambiguës. Désactiver le trafic réel dans les tests automatisés. |
| 10 | Exécuter les scénarios de bout en bout via Compose et un vrai PostgreSQL avec fournisseurs externes simulés. Inspecter journaux, événements du journal de traçabilité et nettoyage du stockage. | Vérifier une seule réservation du stock et une seule transmission du document logique malgré les nouvelles tentatives. Confirmer qu'aucune donnée inter-workflows ni valeur sensible n'apparaît dans les journaux. Consigner résultats réels et écarts. |
| 11 | Écrire le Terraform Google Cloud représentatif et l'exemple GitHub Actions ci-dessous à partir du dépôt implémenté (D2–D3). | Vérifier la liaison d'identité de service, les variables d'entrée, les dépendances de workflow et les conditions d'échec. Documenter les vérifications ignorées. Aucun apply ni déploiement automatique. |
| 12 | Préparer la répétition PIOLET en direct, l'index des livrables du README et la remise GitHub (O1, D1). | Séparer les preuves simulées des preuves en direct. Consigner la démonstration réelle uniquement après sa tenue. Vérifier visibilité du dépôt, fichiers exclus et lien final avant publication autorisée. |

## Graphe CI proposé

Utiliser `.github/workflows/ci.yml` sur les pull requests et les pushs vers la branche par défaut. Utiliser des permissions dépôt en lecture seule. Configurer l'environnement Python à partir de la spécification de dépendances commitée. Les commandes ci-dessous sont des **propositions** tant que les fichiers et outils correspondants n'existent pas.

| Job | Dépend de | Contrôles proposés |
| --- | --- | --- |
| Quality | Checkout et installation Python | `ruff check .` et `ruff format --check .` |
| Unit | Quality | `pytest -q tests --ignore=tests/integration` avec fournisseurs simulés |
| Integration | Quality | Démarrer un PostgreSQL jetable, exécuter les migrations, puis `pytest -q tests/integration` incluant les transactions concurrentes |
| Infrastructure | Checkout et installation Terraform | `terraform -chdir=infra fmt -check`, `terraform -chdir=infra init -backend=false`, puis `terraform -chdir=infra validate` |
| Package | Unit, Integration et Infrastructure | `docker build .` sans push ni déploiement |

Échouer sur tout contrôle requis et ignorer les jobs dépendants. Garder les identifiants cloud et WhatsApp hors de la CI. Signaler les contrôles non exécutés séparément des échecs.

## Démonstration et remise

1. **Répétition PIOLET.** Une fois les tests en direct autorisés et un numéro configuré ainsi qu'un callback HTTPS joignable disponibles, demander 7 m² de STD par la voix. Passer à cinq HYD grand format par texte. Rejeter le devis 1, effectuer explicitement la validation du devis 2 et vérifier le total de 74,00 €, le succès dans le même fil et les sept HYD restants. Répéter la confirmation et contrôler le stock. Exercer l'annulation séparément.
2. **Preuves du workflow médical.** Utiliser uniquement les PDF fictifs et des identités contrôlées. Démontrer les deux parcours autorisés, puis un bilan interverti, une autorisation révoquée et un téléversement répété. Comparer les empreintes sortantes en privé. Capturer uniquement des résultats anonymisés.
3. **Soumission.** Dans le README, lier chaque livrable, lister les prérequis et clés de configuration, expliquer le graphe CI et le périmètre Terraform, et séparer les commandes vérifiées avec résultats observés des instructions non exécutées. Consigner honnêtement les prérequis live restants. Fournir l'URL GitHub relue une fois publiée.
