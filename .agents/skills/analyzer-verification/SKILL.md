---
name: analyzer-verification
description: Vérifier les changements applicatifs de Python Code Analyzer, les preuves TDD et les critères de clôture du milestone concerné.
---

# Vérification

Lire [AGENTS.md](../../../AGENTS.md), le
[plan](../../../docs/technical-plan.md), le diff et les preuves concernées.
Les modifications documentaires seules demandent une vérification des documents,
pas une suite applicative inexistante ou des tests artificiels.

Vérifier Red → Green → Refactor : un Red absent, rétrospectif ou limité au setup
ne satisfait pas le TDD. Vérifier son assertion et sa chronologie.

Exécuter toute la régression disponible et les contrôles configurés :

```console
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
python -m pytest -ra
```

Vérifier les scénarios du milestone :

- M1 : découverte, sous-dossiers inaccessibles, encodages, parsing, non-exécution.
- M2 : packages/namespaces multi-racines, collisions, relatifs, graphes et témoins.
- M3 : métriques, rapports, export, reproductibilité, README, wheel et CI.

Utiliser de vrais fichiers temporaires pour les contrats de lecture ; réserver
les mocks aux erreurs système difficiles à provoquer. Pour M3, comparer les JSON
entre racines déplacées et processus distincts, et vérifier la CLI installée.

Examiner la séparation des responsabilités et la direction des dépendances.
Ne pas imposer de classes/interfaces uniquement pour afficher SOLID.
Ne pas affaiblir les tests ou ajouter des skips pour obtenir PASS.

Rapporter commandes et nombres exacts : passed, failed, errors, skipped.
Présenter chaque contrôle en PASS, FAIL ou SKIPPED, avec les raisons des contrôles
non exécutés. Ne pas déduire une réussite CI de tests locaux. La CI n'est prévue
qu'en M3 ; son absence en M1/M2 doit être indiquée comme telle.

La clôture exige tous les critères du jalon, des preuves TDD valides et une review
indépendante. Une correction exige une nouvelle régression. Cette vérification
n'autorise ni fusion ni milestone supplémentaire.
