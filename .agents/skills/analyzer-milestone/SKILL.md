---
name: analyzer-milestone
description: Implémenter un milestone explicitement autorisé de Python Code Analyzer avec TDD strict et architecture simple respectant SOLID.
---

# Implémentation d'un milestone

Lire [AGENTS.md](../../../AGENTS.md) et le
[plan technique](../../../docs/technical-plan.md).
Identifier le milestone autorisé et ses critères d'acceptation.
Une demande documentaire n'autorise pas l'implémentation.

Inspecter la branche et les modifications existantes. Limiter les changements
au milestone demandé et préserver le travail dont la propriété n'est pas établie.

Pour chaque comportement :

1. Écrire un test utilisant des fichiers synthétiques ou un graphe explicite.
2. Exécuter le test et conserver un Red comportemental avant le code fonctionnel.
3. Écrire le minimum pour Green.
4. Refactorer et réexécuter les tests.

Tracer les commandes et résultats dans docs/evidence/m1.md, m2.md ou m3.md au
jalon concerné. Une erreur de setup/collecte n'est pas Red ; ne pas inventer
la preuve après coup ni affaiblir un test.

Respecter les responsabilités des modules et la direction des dépendances.
Garder Typer et Rich hors du cœur métier ; n'introduire une abstraction que pour
un besoin concret. Ne jamais exécuter/importer le projet cible.
Préserver incertitudes, provenances et ordre déterministe selon le plan.

Avant livraison, lire et appliquer le skill local
[analyzer-verification](../analyzer-verification/SKILL.md).
Préparer les éléments de PR et faire examiner le résultat par un relecteur
distinct. Ne pas compter sa propre review comme indépendante.
Ne pas fusionner ni commencer le milestone suivant sans instruction.
