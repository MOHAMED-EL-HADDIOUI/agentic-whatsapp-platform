# Audit de la présentation française

**22 décembre 2026** · [Audit du film](FRENCH_VIDEO_AUDIT.md) · [Localisation](FRENCH_LOCALIZATION_REPORT.md)

La présentation `.local/deliverables/Predylics_Technical_Presentation_Final_FR.pptx` conserve 14 diapositives au format 16:9. Les diapositives 2 à 4 couvrent PIOLET. Les diapositives 5 à 10 suivent la préparation, la réception et le contrôle de l’ordonnance. Les quatre dernières présentent le socle partagé, les limites et les tests.

## Avant révision

Les 14 vues initiales, leurs notes et les images incluses dans le fichier ont été examinées. Les diapositives 5 à 8 expliquaient les deux exercices, mais la diapositive 12 concentrait les deux fils WhatsApp. La taille des messages rendait la lecture difficile. La différence de numérotation des devis, l’inscription de P01, la confirmation de l’autorisation et la trace du rejet méritaient des vues distinctes. Les titres et le commentaire de certaines diapositives mêlaient français et anglais.

## Revue des diapositives rendues

| N° | Point contrôlé | Correspondance avec le film |
| --- | --- | --- |
| 01 | Les deux objectifs et les deux sources de preuve apparaissent dès l’ouverture. | 00:00 |
| 02 | Les 7 m² exigent 3 STD à 9,20 €. Les 5 HYD grand format sont bien des pièces à 14,80 €. | 00:06–00:21 |
| 03 | La capture réelle montre le devis 3, son remplacement par le 4, la validation du 4 et la confirmation. Le décalage des numéros est expliqué. | 00:06–00:27 |
| 04 | Le tableau de la simulation locale relie les devis 1 et 2 aux mesures du stock. Le devis 1 est refusé. Seul le devis 2 déclenche la réservation. | 00:27–00:51 |
| 05 | Le parcours du médecin et celui du patient sont reliés par une inscription active et une autorisation explicite. | 00:51–00:55 |
| 06 | Les captures de la console locale montrent la configuration et le formulaire d’inscription de P01. | 00:55–01:05 |
| 07 | Le médecin choisit le bon PDF et autorise la version 1 pour P01 dans une boîte de dialogue distincte. | 01:05–01:19 |
| 08 | Deux extraits de la vidéo WhatsApp montrent le bilan à droite, la réponse à gauche et P01 dans le document ouvert. | 01:19–01:24 et 01:30–01:41 |
| 09 | La trace locale montre l’autorisation et la correspondance de l’expéditeur. Le suivi indique une seule tentative simulée. | 01:24–01:30 et 01:52–01:58 |
| 10 | Le bilan P02 dans WhatsApp et le motif de rejet local ont chacun leur légende. Le rejeu du bilan valide est traité séparément du refus d’identité. | 01:41–01:52 |
| 11 | Réception commune dans FastAPI et PostgreSQL, puis règles distinctes pour le catalogue et le traitement médical sans IA. | 01:58–02:05 |
| 12 | Déduplication, nouvelle vérification des droits, contrôle des sessions et traitement manuel des issues incertaines. | 01:46–02:12 |
| 13 | Le [fichier Terraform](../../infra/main.tf) lie Cloud Run à son compte de service. La [configuration GitHub Actions](../../.github/workflows/ci.yml) décrit les contrôles prévus. Leur exécution distante reste à vérifier. | 02:05–02:12 |
| 14 | Mise en regard des captures Sandbox, des tests locaux et des limites de production. La référence de 257 tests réussis et un ignoré est retrouvée. | 02:05–02:17 |

## Sources et intégrité

La conversation PIOLET est recadrée depuis [la capture d’origine](../assets/demo-piolet-whatsapp.png). Les vues médicales WhatsApp proviennent du film source aux environs de 49 et 51 secondes et de [la capture du second bilan](../assets/demo-medical-whatsapp.png). Aucun contenu des messages n’a été réécrit dans les captures. Les formulaires et journaux proviennent d’une nouvelle session locale de la console avec des patients fictifs. Le tableau des commandes reprend les décisions de l’application et les mesures PostgreSQL.

## Contrôles de livraison

- Ouverture avec Microsoft PowerPoint, export des 14 pages en 1 920 × 1 080 et revue visuelle de chaque page. Aperçus à jour dans `.local/previews/presentation-slides-fr/` et `.local/previews/presentation-montage-fr.png`.
- Contrôle des limites des objets, des dimensions du texte rendu et de l’intégrité de l’archive PPTX. Aucun dépassement signalé. Les 14 diapositives contiennent des notes en français.
- Titres, légendes, tableaux et notes rédigés en français. Les captures conservent les codes de statut de l’application, les noms de fichiers et les libellés natifs du navigateur. Les valeurs de configuration visibles sont fictives. Aucun secret ni document de patient réel n’est affiché.
- La réception dans le Sandbox est prouvée par l’ouverture du PDF. Le statut `SENT` présenté sur la diapositive 9 appartient au simulateur local.
