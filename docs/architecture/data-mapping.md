# Audit des fichiers médicaux de test et correspondance des patients

**Constat.** Les deux paires fictives sont cohérentes en interne. Les documents établissent un code patient pour chaque fichier. Aucune des deux paires n'établit de compte WhatsApp ni d'autorisation du patient pour la transmission du document.

## Preuves extraites des pages

J'ai ouvert chaque PDF indépendamment avec PyMuPDF, extrait le texte complet dans l'ordre de lecture, vérifié les objets de page et rendu chaque page pour comparaison visuelle. Chaque fichier comporte une page avec texte intégré, un filet graphique et zéro image matricielle. Tous quatre sont des PDF textuels. Aucun ne contient de page scannée ou mixte, de pièce jointe intégrée ou de champ de formulaire. Aucun OCR n'a été nécessaire.

| Fichier racine | Titre visible | Champ patient¹ | Contrôle indépendant du corps | Préfixe SHA-256² |
| --- | --- | --- | --- | --- |
| `bilan-P01.pdf` | Bilan fictif • P01 | P01 | Résultat simulé pour le premier cas | `b5b98f31b4cb` |
| `ordonnance-P01.pdf` | Ordonnance fictive • P01 | P01 | La ligne destinataire précise P01 | `3c92063c67e6` |
| `bilan-P02.pdf` | Bilan fictif • P02 | P02 | Le résultat simulé diffère du premier cas | `530e0710c5c2` |
| `ordonnance-P02.pdf` | Ordonnance fictive • P02 | P02 | La ligne destinataire précise P02 | `11f4eb628b26` |

¹ Chaque page libelle ce champ `Identifiant patient fictif`. Le titre et le champ concordent sur chaque page. Les deux ordonnances rappellent également le destinataire prévu dans le corps. Toutes les pages s'identifient comme des simulations. Les ordonnances ne contiennent aucune consigne thérapeutique.

² Les préfixes identifient les exemplaires inspectés pour la revue uniquement. Les quatre empreintes complètes diffèrent, y compris pour les deux bilans de longueur égale. Utiliser les empreintes complètes pour les contrôles d'intégrité.

## Paires confirmées et limites

- **P01** — `bilan-P01.pdf` correspond à `ordonnance-P01.pdf`.
- **P02** — `bilan-P02.pdf` correspond à `ordonnance-P02.pdf`.

Ce jeu contient exactement un bilan et une ordonnance par code. Aucun identifiant contradictoire n'est apparu. Le numéro commun en pied de page est un numéro de page. Les noms de fichiers corroborent le contenu. Ni les noms de fichiers, ni les numéros de page, ni la taille du fichier, ni les valeurs de résultat ne constituent des entrées de routage.

Les fichiers ne fournissent ni numéro de téléphone, ni inscription vérifiée d'expéditeur, ni enregistrement d'autorisation du patient, ni état de révocation, ni référence unique de consultation reliant un bilan précis à une version d'ordonnance. Une seconde ordonnance pour le même patient exigerait une sélection explicite du médecin. Ne jamais choisir par défaut le fichier le plus récent.

## Enrôlement proposé des fichiers de test

1. Conserver les fichiers fournis inchangés. Configurer deux identités d'expéditeur synthétiques distinctes hors du contrôle de versions. Associer chacune à un patient sous le numéro professionnel configuré par le médecin.
2. Importer chaque ordonnance dans le stockage privé. Vérifier son code patient interne par rapport au patient sélectionné, enregistrer la version immuable de l'objet et l'empreinte complète, puis exiger une autorisation du patient distincte accordée par le médecin. Démarrer sans aucune autorisation active.
3. Pour cet ensemble fermé de démonstration, enregistrer les deux empreintes connues des bilans en regard de leurs codes patients inspectés. Exiger la concordance de l'expéditeur, du bilan enregistré et de l'autorisation active. Un fichier d'origine renommé doit continuer à correspondre. Un bilan interverti, altéré ou inconnu doit s'arrêter pour revue.
4. Tester P01 et P02 indépendamment et croiser l'envoi des deux bilans en cas négatifs. Révoquer une autorisation, rejouer un webhook et soumettre à nouveau le même bilan sous un nouvel identifiant de message. Attendre l'absence de tout envoi non autorisé ou répété (prévention des doublons).

La liste blanche d'empreintes restreint la démonstration aux octets exacts des fichiers de test. Des bilans ré-encodés ou nouveaux nécessitent un processus fiable d'enrôlement ou de vérification. Ne jamais déduire l'appartenance à partir d'un texte PDF arbitraire. Voir le [workflow médical](architecture.md#medical-workflow) pour les contrôles de transmission du document.
