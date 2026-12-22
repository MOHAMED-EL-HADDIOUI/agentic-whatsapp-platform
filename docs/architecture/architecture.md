# Architecture technique proposée

**Décision soumise à revue.** Utiliser une application Python modulaire dotée de deux points d'entrée : un service webhook FastAPI et un worker durable. Les deux partagent une même image Docker et PostgreSQL. Ce choix maintient le stock, les autorisations et les envois sortants au sein de transactions uniques sans introduire de courtier de messages ni un service distinct par workflow. Le compromis porte sur l'infrastructure partagée. Les frontières d'accès sont imposées par des dépendances explicites, des identifiants cloisonnés et des contraintes de base de données.

## Organisation du dépôt

Tous les chemins d'implémentation ci-dessous sont proposés. Conserver les [six fichiers d'origine](requirements-analysis.md#phase-1-baseline) à la racine.

```text
.
├── AGENTS.md, TEST TECHINIQUE.md, bilan-P0{1,2}.pdf, ordonnance-P0{1,2}.pdf
├── docs/
│   ├── architecture.md
│   ├── requirements-analysis.md
│   ├── data-mapping.md
│   └── implementation-plan.md
├── src/
│   ├── main.py, worker.py, config.py
│   ├── whatsapp/
│   ├── messaging/
│   ├── orders/
│   ├── ai/
│   ├── prescriptions/
│   ├── storage/
│   ├── db/
│   └── audit/
├── migrations/
├── tests/
│   ├── orders/, prescriptions/, whatsapp/, messaging/
│   └── integration/, fakes/
├── infra/main.tf
├── .github/workflows/ci.yml
├── Dockerfile, compose.yaml, .dockerignore
└── README.md, pyproject.toml, .env.example, .gitignore
```

## Responsabilités et dépendances

| Composant | Responsabilité | Dépendances et limites |
| --- | --- | --- |
| `config.py` | Valider au démarrage les identifiants de numéros professionnels, le routage par workflow, les réglages fournisseurs, les limites de taille et les références de secrets. | Environnement ou gestionnaire de secrets. Échouer en cas de routes conflictuelles ou de réglages live incomplets. |
| `main.py` | Assembler FastAPI, les points de terminaison webhook, les contrôles de santé et les limites de requêtes. | Configuration, vérification WhatsApp et écrivain inbox. Aucun appel sortant pendant la réception. |
| `whatsapp/` | Vérifier les défis et signatures, normaliser les événements, récupérer les médias, téléverser les PDF et envoyer textes ou documents dans la conversation d'origine. | Client HTTPS, version Graph API épinglée et identifiants configurés. Implémente les interfaces de messagerie. |
| `messaging/` | Router les événements validés, gérer les baux inbox, ordonner le travail dans un fil, enregistrer les intentions sortantes et réconcilier les accusés de statut. | Unité de travail SQLAlchemy, interfaces de workflows et interface de transport. Aucune sélection de produit ni de patient. |
| `worker.py` | Câbler les processeurs, exécuter une boucle d'interrogation bornée, effectuer de nouvelles tentatives sur les opérations sûres et expédier les réponses en attente. | Messagerie, services de workflows, base de données, journal de traçabilité et adaptateurs fournisseurs. |
| `orders/` | Détenir le catalogue, l'état de conversation, l'analyse déterministe de la validation du devis, l'arithmétique des devis et la réservation du stock. | Dépôt, transaction, interfaces de transcription et d'intention. Produit les données de réponse. |
| `ai/` | Implémenter des fournisseurs interchangeables de reconnaissance vocale et d'extraction d'intention structurée, ainsi que des simulateurs hors ligne. | Contrats de commandes et clients fournisseurs. Aucune écriture de stock, aucun droit d'envoi WhatsApp et aucune entrée du workflow médical. |
| `prescriptions/` | Gérer la configuration du médecin, les inscriptions, l'autorisation du patient, les vérifications de documents, les prises en charge d'envoi et la validation finale. | Dépôts d'identité et d'autorisations, stockage privé et journal de traçabilité. Aucune dépendance IA. |
| `storage/` | Valider les téléversements, diffuser des objets privés et vérifier les versions immuables et empreintes. | Volume local restreint pour le développement ou Cloud Storage privé. Aucune décision sur le destinataire. |
| `db/` et `migrations/` | Implémenter les dépôts, sessions SQLAlchemy, contraintes PostgreSQL, verrous et évolutions de schéma. | Interfaces métier et PostgreSQL. Une transaction courte par transition d'état. |
| `audit/` | Ajouter des enregistrements minimaux dans le journal de traçabilité pour les décisions, accès, changements de configuration et issues d'envoi. | Écrivain transactionnel avec accès en lecture restreint. Exclure les charges utiles. |

Les services métier dépendent de petites interfaces Python. Seuls les points d'entrée choisissent les adaptateurs concrets. Maintenir séparés les historiques de commandes et médicaux. Partager le code de transport, jamais la mémoire conversationnelle.

## Protocole webhook et livraison

1. Exposer `GET /webhooks/whatsapp` en HTTPS pour le défi d'abonnement. Valider le mode et le jeton de vérification avant de renvoyer le défi. Sur `POST`, borner la taille du corps et comparer [la signature Meta](https://developers.facebook.com/docs/graph-api/webhooks/getting-started) au HMAC-SHA256 des octets bruts avec le secret d'application en temps constant. Rejeter les requêtes invalides avant toute analyse ou persistance.
2. Parcourir tous les événements du lot. Résoudre l'identifiant du numéro professionnel destinataire vers exactement un workflow. Utiliser des numéros configurables distincts pour la démonstration. Les routes inconnues ou ambiguës ne peuvent invoquer aucun workflow. Dériver la conversation du numéro destinataire et de l'identifiant d'expéditeur authentifié de l'événement. Ne jamais accepter une autre destination provenant du contenu du message.
3. Insérer chaque message dans une table inbox unique sur `(business_number_id, provider_message_id)` pour la prévention des doublons. Ne persister que les champs nécessaires, chiffrer le contenu transitoire et le faire expirer après traitement. Acquitter la persistance réussie ou les doublons par un code 2xx. En cas de panne de base de données, renvoyer une erreur réessayable. Traiter les statuts de remise séparément via l'identifiant de message fournisseur et le statut, sans déclencher de réponse.
4. Prendre en charge le travail avec des baux bornés et une séquence par fil. Traiter un événement par fil à la fois, y compris la transcription vocale. Récupérer les baux de traitement expirés avec un nouveau jeton de cloisonnement afin que les workers obsolètes ne puissent pas valider. Revérifier l'état après les lectures externes. Mettre en attente de clarification les modifications tardives ou d'ordre ambigu. Maintenir les appels réseau en dehors des transactions de base de données.
5. Valider ensemble les changements métier, l'événement du journal de traçabilité, l'intention outbox unique et la clôture inbox. Sérialiser les réponses sortantes par fil. Utiliser une clé métier unique pour chaque confirmation ou transmission du document médical. Revérifier la pertinence avant d'envoyer les devis en file. Effectuer une nouvelle tentative avec délai progressif et limite maximale uniquement pour les lectures sûres et les échecs certains avant envoi.
6. Persister une réservation d'envoi avant de contacter le fournisseur. Enregistrer son identifiant de message dès acceptation. Suivre séparément l'acceptation et la remise. Un délai expiré, un acquittement perdu ou un arrêt brutal après réservation peut laisser le résultat à l'état **unknown**. Geler cette action, réconcilier à partir d'une preuve de statut fiable ou demander une revue opérateur. Ne jamais renvoyer automatiquement un document incertain. Ce choix préfère un envoi manqué à un doublon. Une transaction de base de données ne peut garantir une livraison exactement une fois au travers d'une API externe.

## Workflow PIOLET (Assistant de commande)

### Interprétation et devis

Pour un numéro de commande, accepter du texte ou récupérer un fichier audio borné et appeler `transcribe(audio, locale)`. Transmettre un texte français minimal à `extract_intent(text, context)`. Valider l'action, la description du produit, la quantité décimale et l'unité obtenues contre un schéma strict et les mots d'origine. Rejeter les valeurs non prises en charge. Poser une question ciblée en cas d'unité manquante, de transcription incertaine, de demandes contradictoires ou de plusieurs produits correspondants. En cas de défaillance du fournisseur, demander une reformulation. Les modèles ne peuvent ni exécuter d'outils, ni choisir les prix, ni autoriser une validation du devis, ni modifier l'état.

Charger le [catalogue initial](requirements-analysis.md#catalogue-and-reference-calculations) une seule fois. Utiliser des décimaux exacts pour les surfaces et des centimes entiers pour la monnaie. Accepter directement les nombres entiers positifs de plaques. Pour une surface positive, calculer `ceil(requested_m² / coverage_m²)`. Rejeter zéro, les valeurs négatives, les plaques fractionnaires et les entrées excessives. Multiplier les plaques entières par le prix unitaire en centimes. Afficher quantités et montants en français. Vérifier la disponibilité avant de proposer un devis. L'émission d'un devis n'effectue aucune réservation du stock.

- Limiter les versions à un fil. Verrouiller l'enregistrement de conversation, incrémenter la version et stocker des instantanés immuables de SKU, quantité, prix unitaire et total. Imposer l'unicité de `(thread_id, version)` et au plus un devis ouvert par fil.
- Une demande de modification invalide immédiatement l'offre précédente, même si le changement nécessite une clarification. Passer en clarification ou émettre le devis suivant. Indiquer quelle version il remplace ainsi que la marche à suivre pour valider, modifier ou annuler. L'annulation ferme l'offre ouverte. Ne jamais réactiver silencieusement une offre antérieure.
- N'accepter qu'une validation du devis explicite et sans ambiguïté nommant la version courante, telle que « Je valide le devis 2 ». Analyser le texte ou une transcription fiable via des règles déterministes. Rejeter toute négation, un simple accord laconique, un mauvais fil, une version périmée ou une entrée vocale peu claire. Redemander confirmation si nécessaire. Ne jamais valider sur la seule base d'une sortie de modèle.

### Validation du devis et réservation du stock atomiques

Utiliser une transaction SQLAlchemy et des [verrous de ligne PostgreSQL](https://www.postgresql.org/docs/current/explicit-locking.html). Verrouiller dans cet ordre la conversation, le devis courant et le stock concerné. Revérifier l'appartenance, la version, l'état ouvert, le prix courant et la disponibilité. Si les conditions du catalogue ont changé, exiger un nouveau devis. Si le stock est insuffisant, clôturer l'offre et expliquer la rupture.

Conditionner la décrémentation du stock à un nombre suffisant d'unités restantes et exiger exactement une ligne affectée. Imposer un stock non négatif et une réservation unique par devis. Insérer la réservation, marquer le devis confirmé et mettre en file une unique réponse de confirmation dans la même validation transactionnelle. Annuler toute la transaction en cas de conflit. Une répétition sous un nouvel identifiant de message renvoie l'état existant sans seconde réservation du stock ni second événement de succès. Deux clients concurrents visant les dernières unités ne peuvent pas gagner tous les deux.

<a id="medical-workflow"></a>
## Workflow médical

Implémenté en Phase 2.6 avec des règles déterministes Python et PostgreSQL (zéro dépendance IA/LLM/embeddings) :

1. **Configurer indépendamment.** Les médecins authentifiés (table `doctors` avec jetons Bearer hachés SHA-256, points de terminaison `/api/medical/*` et CLI `predylics.prescriptions.manage`) gèrent l'identifiant du numéro professionnel récepteur actif (`medical_settings`), enregistrent les patients avec des identifiants cliniques distincts et des numéros WhatsApp E.164 normalisés (`registrations`), téléversent des ordonnances PDF immuables (`prescriptions`), accordent/révoquent/remplacent explicitement l'autorisation du patient (`authorizations`), consultent l'historique et le journal de traçabilité, et réconcilient les transmissions `UNKNOWN`. La rotation du numéro professionnel récepteur révoque automatiquement les liaisons antérieures.
2. **Résoudre l'expéditeur.** Rechercher exactement une inscription active et non révoquée pour le numéro professionnel récepteur actif et la clé d'expéditeur WhatsApp vérifiée (`sender_key` + E.164 normalisé). Rejeter les identités inconnues, inactives ou conflictuelles avant de télécharger le média. Un nom, un code dans un PDF ou un numéro fourni par l'utilisateur n'établit jamais l'identité de l'expéditeur WhatsApp.
3. **Valider le bilan.** Récupérer le PDF via `MediaFetcher` (`LocalMediaFetcher` hors ligne en Phase 2.6 ; récupération réelle Meta WhatsApp Cloud API dans une phase ultérieure). Appliquer les limites d'octets et de pages, la signature PDF (`%PDF-1.x`/`2.x`), `%%EOF`, l'absence de chiffrement, le rejet de contenu actif (`/JavaScript`, `/JS`, `/OpenAction`, `/Launch`, `/AA`, `/EmbeddedFile`, `/RichMedia`, `/XFA`), le calcul d'empreinte SHA-256 et l'extraction déterministe de l'identifiant clinique du patient. Rejeter les identifiants absents, ambigus ou discordants. Ne jamais interpréter les valeurs biologiques ni transmettre de données médicales à l'IA.
4. **Résoudre l'autorisation du patient.** Exiger exactement une autorisation active, explicitement `authorized`, non expirée, non révoquée et non remplacée pour le patient. Les ordonnances téléversées démarrent à l'état `pending` ; un remplacement marque les autorisations antérieures `superseded` et laisse la nouvelle version `pending` jusqu'à autorisation explicite.
5. **Réserver l'envoi une seule fois (prévention des doublons).** Sérialiser les transmissions concurrentes sous verrous de ligne et verrous consultatifs PostgreSQL (`ReportReceipt`, `Outbox`, `Delivery` avec `idempotency_key` unique, `report_id` unique et `authorization_id` unique). Les messages dupliqués et bilans renvoyés sont supprimés et enregistrés au journal de traçabilité sans planifier de second envoi.
6. **Revalider immédiatement avant la transmission du document.** Sous verrou dans `dispatch_one_medical`, vérifier le numéro professionnel actif, l'inscription active correspondant à l'expéditeur d'origine et au numéro E.164 destinataire, l'appartenance du bilan, l'appartenance de l'ordonnance, l'autorisation active explicite, l'absence de transmissions concurrentes et l'intégrité SHA-256 des octets de l'ordonnance stockée dans le coffre privé (`LocalPrivateStorage` ou `CloudObjectStorage`). Tout échec (y compris une révocation survenue après la mise en file) marque la transmission `FAILED` et bloque tout appel de transport. Les échecs certains avant envoi (`NotSent`) font l'objet d'une nouvelle tentative avec délai progressif jusqu'à `WORKER_MAX_ATTEMPTS`. Les délais expirés ou acquittements perdus persistent `Delivery.status = 'UNKNOWN'` (`Outbox.state = 'unknown'`) sans nouvelle tentative automatique ; les médecins les résolvent via `POST /api/medical/deliveries/{id}/reconcile`.

Tous les refus produisent des codes de motif minimaux dans `audit_events` et n'envoient aucun PDF. Ne jamais deviner une correspondance ni basculer vers l'assistant de commande.

## Sécurité et exploitation

- Suivre les [recommandations OWASP sur le téléversement de fichiers](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html). Utiliser des clés générées opaques, un stockage privé, le chiffrement au repos et TLS. Séparer les bilans temporaires des ordonnances approuvées. Empêcher les liens publics et les écrasements. Restreindre l'accès en lecture au worker médical et au médecin autorisé. Supprimer les médias temporaires après usage avec nettoyage par expiration pour les tâches interrompues.
- Conserver identifiants, chaînes de connexion, correspondances d'expéditeurs, volumes locaux, documents réels et états Terraform hors de Git et des contextes Docker. Ne commiter que les noms de variables et des valeurs fictives sûres. Protéger les identifiants au repos et employer des clés de recherche cloisonnées. Limiter l'accès par workflow. Désactiver la journalisation des corps, jetons en requête et débogages fournisseurs.
- Ajouter au journal de traçabilité horodatage, identifiant de corrélation opaque, rôle et identifiant interne de l'acteur, action, version, issue et code de motif. Enregistrer changements d'autorisation, refus, réservations et tentatives d'envoi. Exclure numéros de téléphone, texte PDF, audio brut, transcriptions, corps de messages et secrets. Restreindre la lecture du journal de traçabilité et définir des calendriers de suppression avant usage réel.
- Utiliser exclusivement des dossiers fictifs. Examiner la [WhatsApp Business Messaging Policy](https://business.whatsapp.com/policy), la réglementation applicable aux données de santé et les garanties contractuelles avant d'envisager des documents réels. Aucune éligibilité ni conformité de production n'a été établie.

## Exécution et déploiement

**Local.** Docker Compose exécute une API non-root, un worker et PostgreSQL. Monter le stockage privé de développement en dehors du dépôt. Garder par défaut les fournisseurs sortants simulés. Exécuter une étape de migration distincte avant de démarrer les processus.

**Esquisse Google Cloud.** Paramétrer projet, région et image dans `infra/main.tf`. Associer un `google_service_account` dédié au `google_cloud_run_v2_service` via `template.service_account` conformément à la [configuration d'identité de service Cloud Run](https://docs.cloud.google.com/run/docs/configuring/services/service-identity). N'exposer que le webhook et des points de terminaison de santé minimaux. Garder les commandes d'administration privées.

Pour le worker, prévoir un processus privé fonctionnant en continu avec CPU alloué hors requêtes et au moins une instance. Cela engendre un coût d'inactivité. Documenter les dépendances envers Cloud SQL for PostgreSQL, Cloud Storage restreint, Secret Manager et Artifact Registry. N'accorder au service d'entrée que les privilèges de vérification webhook et d'écriture inbox. Utiliser des identités de worker distinctes pour le workflow médical et le traitement des commandes lors des déploiements cloud. Aucune infrastructure n'est provisionnée ici.

**CI.** Le [plan d'implémentation](implementation-plan.md) définit le graphe de jobs GitHub Actions et les conditions d'arrêt. Construire sans publier. Garder les vrais identifiants et le trafic réel hors des pull requests.
