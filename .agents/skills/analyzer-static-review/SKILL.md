---
name: analyzer-static-review
description: Réaliser une review indépendante de Python Code Analyzer sur la correction statique, les graphes, les métriques, SOLID et le déterminisme.
---

# Review indépendante

Lire [AGENTS.md](../../../AGENTS.md), le
[plan](../../../docs/technical-plan.md), le diff et les preuves disponibles.
Ne pas modifier code, tests ou configuration pendant la review. Un rapport peut
être rédigé si la demande l'inclut, dans docs/reviews au milestone correspondant.

Si vous êtes l'auteur de l'implémentation, qualifier l'examen d'auto-review.
Un relecteur distinct doit effectuer la review indépendante. Ne pas présenter
une review documentaire comme une vérification de code applicatif inexistant.

Examiner les garanties applicables au milestone :

- Absence d'import/exécution cible, y compris find_spec et import_module.
- Découverte partielle, erreurs explicites et compteurs sans fichiers inventés.
- Contextes de package, relatifs, collisions et préfixes incompatibles.
- Package régulier masquant une portion namespace sur une autre racine.
- Références certaines/candidates, externes et limites dynamiques.
- Provenances, déduplication et conservation des fichiers invalides.
- Composantes correctes et chaque transition des témoins réellement présente.
- Distinction entre composantes, témoins et tous les cycles élémentaires.
- Métriques explicables, candidats identifiables et valeurs indisponibles.
- Déterminisme des rapports et protection des sources pendant l'export.
- Responsabilités séparées, dépendances et absence d'abstractions superflues.
- Tests comportementaux, régression et preuves TDD préalables au code.

Exécuter les contrôles pertinents et, au besoin, des probes dans un dossier
temporaire isolé, sans modifier le repository. Comparer les petites composantes
à un oracle de joignabilité indépendant ; ne pas reprendre Tarjan comme seul
oracle de Tarjan.

Distinguer défaut confirmé, limite documentée et hypothèse non vérifiée.
Pour chaque finding : sévérité, emplacement précis, reproduction et impact.
Signaler les contrôles manquants et leurs limites sans inventer de résultats.

Conclure par APPROVE ou CHANGES REQUESTED avec les résultats observés.
Ne pas corriger ni fusionner la PR dans cette phase.
