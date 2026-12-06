# Python Code Analyzer — consignes du repository

## Référence et autorisation

Suivre [le plan technique](docs/technical-plan.md).

Une demande documentaire n'autorise aucune implémentation applicative.
Implémenter uniquement le milestone explicitement autorisé ; ne pas commencer
le suivant sans instruction. Le plan décrit le travail prévu, pas son état réel.

Avant toute modification, lire les consignes applicables, inspecter le dossier,
la branche et les changements existants. Préserver les modifications dont la
propriété n'est pas établie. Ne pas modifier les skills ou réglages personnels.

## Architecture et SOLID

Utiliser Python 3.14, ast, Typer, Rich, pytest, Ruff et mypy.

Appliquer SOLID proportionnellement à ce petit projet :

- **SRP** : séparer découverte, parsing, résolution, graphes, métriques et rapports.
- **OCP** : isoler décisions et formats pour permettre des changements locaux ;
  ne pas construire de framework de plugins.
- **LSP** : respecter les contrats des abstractions éventuellement introduites ;
  privilégier la composition et éviter l'héritage sans besoin.
- **ISP** : proposer des fonctions et interfaces petites et cohérentes.
- **DIP** : garder Typer et Rich hors du cœur métier ; la CLI orchestre les
  fonctions métier et la présentation consomme leurs résultats.

Privilégier les fonctions typées et les dataclasses. Introduire une abstraction
uniquement pour un besoin concret. Ne pas ajouter de couche générique, factory,
repository ou conteneur d'injection sans justification fonctionnelle.

Respecter les dépendances et exclusions du plan. Aucun backend, base de données,
frontend, LSP, plugin applicatif ou analyse inter-langages.

## Garanties de l'analyse

Ne jamais importer ni exécuter le projet cible. Ne pas utiliser import_module,
find_spec, exec, eval ou runpy pour résoudre ses imports.

Résoudre les dépendances depuis l'AST et l'index des fichiers. Conserver les
collisions, incertitudes et provenances. Ne jamais présenter une arête candidate
comme certaine. Ne pas simuler sys.path par l'ordre des options source-root.

Un conflit entre package régulier et portion namespace de plusieurs racines
produit une résolution incertaine, sans arête certaine pour la cible concernée.

Les cycles décrivent des références statiques, sans garantir un échec runtime.
Les métriques sont des indicateurs documentés, sans score opaque.

Un dossier imbriqué inaccessible rend l'analyse partielle : diagnostic, poursuite
des autres branches et code 1. Ne pas inventer le nombre de fichiers manquants.
Une racine inaccessible constitue une erreur fatale, code 2.

## TDD strict

Pour tout comportement nouveau ou corrigé :

1. Écrire le test avant le code fonctionnel.
2. Exécuter et conserver un échec **Red** comportemental avant l'implémentation.
3. Implémenter le minimum pour **Green**.
4. **Refactorer** avec les tests verts.
5. Exécuter toute la régression disponible.

Un problème d'installation ou de collecte ne constitue pas un Red valide.
Le squelette nécessaire à la collecte est distingué du développement fonctionnel.
Ne jamais inventer de preuve Red rétrospective, affaiblir les assertions,
supprimer un test ou ajouter des skips pour obtenir PASS.

Utiliser des repositories synthétiques dans des dossiers temporaires, sans jamais
les importer. Tester les garanties observables, pas une copie de l'implémentation.
Réserver les mocks aux erreurs système difficiles à provoquer proprement.

Les documents seuls ne nécessitent pas de tests applicatifs artificiels.
Conserver les preuves TDD dans docs/evidence/m1.md, m2.md ou m3.md lors du
milestone correspondant : commandes, tests, assertion Red, Green et Refactor.

## Vérification

Lorsque la configuration correspondante existe, exécuter dans l'environnement du
projet :

```console
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
python -m pytest -ra
```

Exécuter la régression complète après chaque milestone et correction.
Rapporter les commandes réellement exécutées et les nombres exacts : passed,
failed, errors et skipped. Distinguer **PASS**, **FAIL** et **SKIPPED**.
Un contrôle non exécuté ne vaut pas PASS. Ne pas déclarer la CI verte à partir
des seuls contrôles locaux. La CI est livrée en M3.

## Déterminisme

Utiliser des identifiants relatifs POSIX et des collections ordonnées.
Ne pas dépendre de l'ordre du disque ou des sets, ni des packages installés
pour résoudre les imports du projet. Ne pas inclure de timestamp ou de chemin
absolu dans les rapports JSON. Une métrique indisponible ne vaut pas zéro.
Tester la reproductibilité entre processus et racines différentes.

## Git et review

Travailler sur une branche dédiée ; aucun développement sur main.
Utiliser des commits atomiques Conventional Commits et stager uniquement les
chemins appartenant à la tâche. Préserver le travail existant ; ne pas utiliser
de commande destructive ou de force-push.

Préparer une PR par milestone lorsque le distant est disponible. Inclure
comportements, preuves TDD, contrôles et limites. Ne pas inventer de PR, de
résultat CI ou d'état distant. L'étape documentaire actuelle n'initialise pas Git.

Exiger une review par une personne ou un agent distinct de l'auteur.
Une auto-review ne compte pas comme review indépendante. Conserver le rapport
dans docs/reviews/m1.md, m2.md ou m3.md lors du milestone correspondant.
Corriger les findings confirmés avec leurs tests, puis refaire les contrôles.
Ne pas fusionner ni activer auto-merge sans instruction explicite.

## Skills locaux

Lire le skill correspondant avant d'effectuer la tâche :

- [analyzer-milestone](.agents/skills/analyzer-milestone/SKILL.md) : implémenter un
  milestone autorisé.
- [analyzer-verification](.agents/skills/analyzer-verification/SKILL.md) : vérifier
  les changements applicatifs et les critères de clôture.
- [analyzer-static-review](.agents/skills/analyzer-static-review/SKILL.md) :
  réaliser une review indépendante de l'analyse statique.

Les skills concernent le travail sur le dépôt ; ce ne sont pas des plugins de
l'application. Le skill personnel git-workflow peut compléter les règles Git
lorsqu'il est disponible, sans devenir une dépendance de ce repository.

## Communication

Plan et comptes rendus en français. Code, identifiants, messages CLI et README
en anglais. Rapporter les résultats observés, les limites et contrôles manquants.
Ne pas déclarer un milestone terminé si un critère obligatoire manque.
