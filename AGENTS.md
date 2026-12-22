# Directives du dépôt

## Structure du projet

Commencez par `TEST TECHINIQUE.md`, l’énoncé en français des deux exercices WhatsApp. La racine contient également les bilans d’analyses fictifs (`bilan-P01.pdf`, `bilan-P02.pdf`) et les ordonnances correspondantes (`ordonnance-P01.pdf`, `ordonnance-P02.pdf`). Conservez ces noms de fichiers afin que les tests puissent apparier les jeux d’essai par identifiant patient.

Lors de l’ajout de code, privilégiez `src/orders/` (ou `src/predylics/orders/`) pour PIOLET et `src/prescriptions/` (ou `src/predylics/prescriptions/`) pour la transmission d’ordonnances. Reproduisez cette organisation sous `tests/`. Séparez l’intégration WhatsApp partagée des règles métier propres à chaque workflow.

## Commandes de développement

Exécutez ces commandes PowerShell depuis la racine du projet pour consulter l’énoncé et lister les jeux d’essai.

```powershell
Get-Content -LiteralPath '.\TEST TECHINIQUE.md'
Get-ChildItem -File -Filter '*.pdf' | Sort-Object Name
```

L’énoncé laisse la pile technologique libre. Aucun script de compilation, de démarrage ou de test n’était présent initialement. Au fur et à mesure de l’implémentation de chaque exercice, ajoutez les commandes d’installation et d’exécution dans `README.md`. Identifiez chaque livrable et distinguez clairement les commandes vérifiées des étapes proposées.

## Style de code et configuration

Utilisez le formateur standard et les conventions d’indentation du langage choisi. Conservez les codes catalogue `STD`, `HYD` et `MINI`. Rendez les numéros WhatsApp et les associations d’ordonnances autorisées configurables sans modifier le code source. Excluez les identifiants secrets et les données réelles de patients des commits et des journaux.

## Directives de test

Aucun framework de test ni seuil de couverture n’est imposé au départ. Nommez les tests selon le comportement attendu, par exemple `rejects_superseded_quote`.

- **Commandes (PIOLET)** — Demandez 7 m² de plaques standard et vérifiez l’obtention de 3 plaques. Basculez sur 5 plaques HYD pour 74,00 €. Vérifiez que seule la validation du devis de remplacement déclenche la réservation du stock. Exercez le texte et la voix dans le même fil WhatsApp.
- **Ordonnances (Workflow médical)** — Vérifiez l’expéditeur et l’autorisation du médecin avant de répondre dans le fil d’origine. Testez les deux identifiants patients, les expéditeurs inconnus et les envois en double. Rejouer un message ne doit jamais transmettre une seconde ordonnance.

## Livraison et revue

Dans `infra/main.tf`, paramétrez le projet Google Cloud, la région et l’image conteneur. Montrez comment le service applicatif utilise son identité d’exécution. Documentez un pipeline GitLab CI/CD ou fournissez un exemple GitHub Actions reflétant le dépôt réel.

Utilisez des titres de commit courts et à l’impératif (par exemple `Reject superseded quotes` ou équivalent concis). Dans les pull requests, identifiez l’exercice, décrivez le changement de comportement, liez les tickets associés et listez les vérifications effectuées. Anonymisez toute preuve de démonstration WhatsApp.
