# Rapport de localisation française • Predylics

**Révision du 22 décembre 2026** · [Audit vidéo](FRENCH_VIDEO_AUDIT.md) · [Audit de la présentation](FRENCH_PRESENTATION_AUDIT.md)

## 1. Livraison et vérifications

Les deux exercices de [l’énoncé](../../TEST%20TECHINIQUE.md) sont présentés dans un même film et un diaporama de 14 pages. Les fichiers multimédias se trouvent dans `.local/deliverables/`, hors Git.

| Livrable | Version française contrôlée |
| --- | --- |
| `predylics-technical-demo-final-FR.mp4` | 2 min 17 s, 1 920 × 1 080, 30 images/s. Titres et commentaires écrits en français. Aucune narration sonore. |
| `predylics-technical-demo-final-FR.srt` | 28 sous-titres UTF-8 synchronisés. La piste intégrée `mov_text` porte le code `fra` et est sélectionnée par défaut. |
| `Predylics_Technical_Presentation_Final_FR.pptx` | 14 diapositives et 14 notes en français. Rendu et contrôle dans PowerPoint. |

### Concordance du vocabulaire et des preuves

| Question | Réponse présentée dans les deux supports |
| --- | --- |
| Pourquoi deux séries de numéros ? | Le fil WhatsApp utilisé pour la répétition était déjà ouvert. Ses devis 3 et 4 correspondent aux devis 1 et 2 d’un nouveau fil local. Les images conservent la numérotation réelle. |
| Qu’est-ce qui change après la validation ? | 7 m² STD donnent 3 plaques à 27,60 € au total. L’offre de remplacement porte sur 5 HYD à 74,00 €. Le stock mesuré en local passe de 12 à 7 après une seule réservation. |
| Quel PDF est reçu ? | P01 envoie `bilan-P01.pdf`. La pièce reçue dans le même fil s’appelle `prescription.pdf` et indique P01 à l’ouverture. L’exécution locale compare l’empreinte du fichier envoyé à celle de `ordonnance-P01.pdf`. |
| Comment lire le journal ? | La console locale indique une seule tentative pour P01. Le rejeu du même message ne déclenche aucun envoi. Le bilan de P02 envoyé par P01 est refusé pour discordance d’identité. |
| Que signifie la mention « Simulation locale » ? | L’application et PostgreSQL fonctionnent réellement avec un transport de test. Le journal de cette exécution est distinct des images du Sandbox Meta. |

Les prix utilisent la virgule décimale, les quantités distinguent m² et pièces. Les références STD, HYD et MINI, les identifiants P01 et P02, les noms des fichiers et les codes techniques sont conservés. Les captures authentiques peuvent contenir des termes de l’interface tels que `Choose File`, `MATCHED` ou `SENT`. Les explications et notes sont en français. Les numéros de la console sont des exemples ou des valeurs de test.

### Régression et limites

Le 22 décembre 2026, la commande `.venv/Scripts/python.exe -m pytest -q -rs` a été exécutée avec `PREDYLICS_TEST_URL` dirigée vers une instance PostgreSQL 17 isolée, les tests réels WhatsApp étant désactivés. Résultat obtenu en 54,47 s — **257 tests réussis et un ignoré**. Il s’agit du test facultatif [test_live_smoke.py](../../tests/whatsapp/test_live_smoke.py). Le journal est conservé dans `.local/revue/pytest.log`.

Les images Meta proviennent de la répétition enregistrée. Aucun nouveau message n’a été envoyé. L’usage téléphonique de la voix, les services distants, la chaîne hébergée, le déploiement Google Cloud et la conformité de production n’ont pas été validés dans cette révision.

Les originaux anglais et la vidéo WhatsApp source sont préservés. Les versions françaises antérieures sont sauvegardées dans `.local/revue/avant/`. Le code applicatif, les tests et l’infrastructure n’ont pas été modifiés pour ce montage. L’inventaire documentaire ci-dessous provient de la localisation antérieure et reste distinct des vérifications multimédias de cette révision.


## 2. Inventaire complet des fichiers Markdown localisés

### 2.1 Racine & exercices (5 fichiers)
- [README.md](../../README.md) — Point d’entrée français complet en 12 sections présentant distinctement l’**Exercice 1 — Assistant de commande WhatsApp PIOLET** et l’**Exercice 2 — Workflow médical sécurisé**.
- [AGENTS.md](../../AGENTS.md) — Directives de dépôt en français conservant toutes les règles de nommage, tests, sécurité et livraison.
- [TEST TECHINIQUE.md](../../TEST%20TECHINIQUE.md) — **Préservé strictement inchangé** comme énoncé canonique d’origine (déjà en français).
- [docs/exercises/EXERCISE_1_PIOLET.md](../exercises/EXERCISE_1_PIOLET.md) — Fiche technique complète de l’Exercice 1 (catalogue `STD`/`HYD`/`MINI`, distinction `5 m² HYD = 29,60 €` vs `5 plaques HYD = 74,00 €`, flux voix/texte et verrous `FOR UPDATE`).
- [docs/exercises/EXERCISE_2_MEDICAL.md](../exercises/EXERCISE_2_MEDICAL.md) — Fiche technique complète de l’Exercice 2 (Zéro-IA, jeux fictifs `P01`/`P02`, console `/doctor`, revalidation 7 points, prévention des doublons et `UNKNOWN`).

### 2.2 Architecture & ingénierie IA (`docs/architecture/`, 13 fichiers)
- [design-brief.md](../architecture/design-brief.md)
- [architecture-overview.md](../architecture/architecture-overview.md)
- [architecture-audit.md](../architecture/architecture-audit.md)
- [architecture-compliance-matrix.md](../architecture/architecture-compliance-matrix.md)
- [system-design-20-concepts.md](../architecture/system-design-20-concepts.md)
- [ai-engineering-audit.md](../architecture/ai-engineering-audit.md)
- [architecture-decisions.md](../architecture/architecture-decisions.md)
- [security-and-reliability.md](../architecture/security-and-reliability.md)
- [risk-register.md](../architecture/risk-register.md)
- [architecture.md](../architecture/architecture.md)
- [data-mapping.md](../architecture/data-mapping.md)
- [requirements-analysis.md](../architecture/requirements-analysis.md)
- [implementation-plan.md](../architecture/implementation-plan.md)

### 2.3 Opérations, sécurité & infrastructure (`docs/operations/` & `infra/`, 5 fichiers)
- [docs/operations/CI_CD.md](../operations/CI_CD.md)
- [docs/operations/DEPLOYMENT_GUIDE.md](../operations/DEPLOYMENT_GUIDE.md)
- [docs/operations/PRODUCTION_READINESS.md](../operations/PRODUCTION_READINESS.md)
- [docs/operations/SECURITY_REVIEW.md](../operations/SECURITY_REVIEW.md)
- [infra/README.md](../../infra/README.md)

### 2.4 Soumission & audits (`docs/submission/`, 13 fichiers : 10 traduits + 3 nouveaux rapports FR)
- [DEMO_GUIDE.md](DEMO_GUIDE.md)
- [FINAL_ACCEPTANCE_AUDIT.md](FINAL_ACCEPTANCE_AUDIT.md)
- [GITHUB_PUBLICATION_MANIFEST.md](GITHUB_PUBLICATION_MANIFEST.md)
- [PRESENTATION_AUDIT.md](PRESENTATION_AUDIT.md)
- [REPOSITORY_ORGANIZATION_REPORT.md](REPOSITORY_ORGANIZATION_REPORT.md)
- [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md)
- [SUBMISSION_SUMMARY.md](SUBMISSION_SUMMARY.md)
- [VIDEO_AND_PRESENTATION_FINAL_REPORT.md](VIDEO_AND_PRESENTATION_FINAL_REPORT.md)
- [VIDEO_AUDIT.md](VIDEO_AUDIT.md)
- [VIDEO_STORYBOARD.md](VIDEO_STORYBOARD.md)
- [FRENCH_VIDEO_AUDIT.md](FRENCH_VIDEO_AUDIT.md)
- [FRENCH_PRESENTATION_AUDIT.md](FRENCH_PRESENTATION_AUDIT.md)
- [FRENCH_LOCALIZATION_REPORT.md](FRENCH_LOCALIZATION_REPORT.md) *(ce document)*

### 2.5 Standards de référence locaux (`.local/reference/`, hors Git)
- `.local/reference/System Design Compliance Protocol_FR.md` *(original EN intact : SHA-256 `894668CC...076B`)*
- `.local/reference/Five-Layer Architecture Compliance Audit & Refactoring_FR.md` *(original EN intact : SHA-256 `E306DEBC...2F14`)*

---
