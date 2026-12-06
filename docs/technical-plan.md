# Python Code Analyzer — plan technique

Date : 5 novembre 2026. Statut : M1 à M3 implémentés et vérifiés ; reviews M3 et
globale APPROVE, CI du correctif verte. Voir docs/evidence/m1.md,
docs/evidence/m2.md, docs/evidence/m3.md, docs/evidence/global-verification.md
et docs/reviews/global-review.md. La fusion est suivie séparément sur GitHub.
Ce document intègre les deux précisions de la review indépendante du plan :
conflits packages/namespaces multi-racines et découverte de sous-dossiers
inaccessibles. M1 à M3 ont été explicitement autorisés par l'utilisateur ; le plan
n'autorise pas à lui seul le démarrage d'un milestone supplémentaire.

## 1. Objectif et périmètre

Créer un outil CLI analysant récursivement un repository Python sans importer
ni exécuter son code. Il doit découvrir les sources, construire leurs AST,
résoudre les imports lorsque possible, construire un graphe interne, détecter
les composantes cycliques, mesurer couplage et structure, puis produire un
rapport terminal ou JSON avec ses limites explicites.

La version démontre AST, graphes, algorithmes, analyse statique, modularité,
programmation CLI et conception d'outils développeur.

Périmètre limité à trois milestones. Aucun backend web, base de données,
frontend, LSP, plugin applicatif, analyse inter-langages, cache persistant ou
parallélisation. Aucun suivi des réexportations ou interpréteur symbolique.
Charge indicative : cinq à sept journées pour une personne expérimentée,
hors délais de review ; la résolution multi-racines est le principal risque
d'estimation. Préserver les exclusions au lieu d'étendre la version.

## 2. Stack et conventions

| Élément | Choix initial |
| --- | --- |
| Interpréteur | CPython 3.14, référence 3.14.6 |
| Sources et AST | Bibliothèque standard : pathlib, os, tokenize, ast |
| CLI | Typer 0.27.3 |
| Terminal | Rich 15.0.0 |
| Tests | pytest 9.2.0 |
| Lint/format | Ruff 0.17.3 |
| Typage | mypy 2.4.1, mode strict |
| Packaging | pyproject.toml, disposition src, setuptools 84.2.1 |
| Environnement | venv et pip |
| Distribution/package | python-code-analyzer / python_code_analyzer |
| Commande | pyanalyzer |

Ces versions sont des choix initiaux, pas une installation vérifiée. M1 doit
vérifier leur installation commune en environnement vierge, figer les versions
directes et transitives dans requirements-dev.lock et inclure setuptools dans
ce verrouillage pour les installations sans isolation de build.

`requires-python = ">=3.14,<3.15"`. Ruff cible py314, longueur de ligne 100,
règles E4, E7, E9, F, I, UP, B. Mypy vérifie src et tests en mode strict avec
python_version = "3.14". Code, identifiants, CLI et README en anglais ; plan
et comptes rendus en français. Dépendances applicatives directes : Typer et
Rich seulement. Aucun NetworkX, Pydantic ou framework de configuration.

Sources des versions retenues : [Typer](https://pypi.org/project/typer/),
[Rich](https://pypi.org/project/rich/), [pytest](https://pypi.org/project/pytest/),
[Ruff](https://pypi.org/project/ruff/), [mypy](https://pypi.org/project/mypy/),
[setuptools](https://pypi.org/project/setuptools/).

## 3. Architecture simple et SOLID

Le package src/python_code_analyzer contient, au fur et à mesure des besoins :

| Module | Responsabilité |
| --- | --- |
| models | Dataclasses et types de données partagés |
| discovery | Parcours des fichiers et exclusions |
| parsing | Lecture, encodages, parsing et diagnostics locaux |
| indexing | Noms logiques des modules, packages et candidats |
| imports | Extraction et résolution des références d'import |
| graph | Graphe, Tarjan et témoins de cycles |
| metrics | Couplage et indicateurs structurels |
| analysis | Orchestration des étapes |
| reporting | Rendu Rich et sérialisation JSON |
| cli | Options, validation, sorties et codes de retour |

Ajouter uniquement __init__.py et __main__.py nécessaires au packaging.
Ne pas créer de modules vides pour anticiper un milestone ultérieur.

Flux : options → découverte → index → parsing fichier par fichier → faits
d'import et métriques → résolution → graphe → cycles et couplage → modèle de
rapport commun → terminal ou JSON. Libérer chaque AST après extraction.

Application proportionnée de SOLID :

- SRP : une responsabilité par module, fonctions petites et cohérentes.
- OCP : isoler règles et formats pour des changements locaux ; aucun moteur
  générique de plugins ou mécanisme d'extension anticipé.
- LSP : respecter les contrats si une abstraction apparaît ; pas de hiérarchie
  d'héritage imposée.
- ISP : interfaces minimales plutôt qu'un service d'analyse universel.
- DIP : le cœur métier dépend de la bibliothèque standard, sans Typer ni Rich.
  L'orchestration assemble les fonctions ; la présentation consomme les modèles.

Privilégier fonctions typées, dataclasses et composition. Pas de repository,
factory ou conteneur d'injection sans besoin démontré. Les tests de fichiers
utilisent le vrai système de fichiers temporaire, pas une abstraction imposée.

### Interfaces internes

```python
discover_files(root: Path, excludes: tuple[str, ...]) -> DiscoveryResult
parse_file(source: SourceFile) -> ParseResult
build_module_index(
    sources: tuple[SourceFile, ...], source_roots: tuple[Path, ...]
) -> ModuleIndex
extract_imports(
    source: SourceFile, tree: ast.Module
) -> tuple[ImportReference, ...]
resolve_imports(
    references: tuple[ImportReference, ...], index: ModuleIndex
) -> ResolutionResult
build_graph(
    sources: tuple[SourceFile, ...], resolutions: ResolutionResult
) -> DependencyGraph
find_cycles(graph: DependencyGraph) -> tuple[CycleGroup, ...]
measure_structure(tree: ast.Module) -> StructuralMetrics
analyze(root: Path, options: AnalysisOptions) -> AnalysisReport
```

Ces signatures sont des contrats prévus, pas du code déjà implémenté.

Modèles principaux :

- SourceFile : identifiant relatif POSIX, chemin, module et package éventuels.
- Diagnostic : code stable, sévérité, chemin relatif, position éventuelle,
  message. Ligne à partir de 1 ; si une colonne est exposée, column_utf8 est
  l'offset UTF-8 à partir de 0, avec conversion des offsets SyntaxError.
- ImportReference : source, forme, module, noms, niveau relatif, position.
- ResolvedImport : référence, classification, cibles et justification.
- DependencyEdge : source, cible, certitude, provenances.
- CycleGroup : membres, témoin fermé, présence de candidats dans la composante.
- StructuralMetrics : nombre de nœuds AST, décisions, profondeur maximale.
- AnalysisReport : configuration effective, résultats, compteurs, diagnostics.

ParseResult transporte un AST éventuel et ses diagnostics ; le rapport final
ne conserve aucun AST. Les erreurs attendues de fichier sont des résultats,
pas des exceptions interrompant tout le repository.

## 4. Contrats CLI, fichiers et parsing

```console
pyanalyzer --help
pyanalyzer --version
pyanalyzer analyze .
pyanalyzer analyze ./repository --source-root src
pyanalyzer analyze . --source-root . --source-root src
pyanalyzer analyze . --exclude "tests/*"
pyanalyzer analyze . --format json
pyanalyzer analyze . --format json --output analysis.json
python -m python_code_analyzer analyze .
```

ROOT vaut `.` par défaut. --source-root et --exclude sont répétables.
--format accepte text ou json, text par défaut. --output est réservé au JSON.
Une combinaison invalide produit le code 2. Aucun réglage de seuil, filtre de
cycles ou politique fail-on supplémentaire dans cette version.

| Code | Signification |
| --- | --- |
| 0 | Traitement complet ; avertissements, cycles et métriques élevées possibles |
| 1 | Traitement partiel : erreur de découverte locale, lecture, encodage ou parsing |
| 2 | Usage invalide, racine invalide/inaccessible, erreur fatale ou export impossible |

JSON stdout exclusivement, sans décoration ni progression. En export fichier,
aucun rapport sur stdout ; confirmation et erreurs fatales sur stderr.

### Découverte

Parcours déterministe avec pile explicite, entrées triées et suffixe exact .py.
Ne suivre aucun lien symbolique de fichier ou dossier ; leurs exclusions sont
visibles comme diagnostics informatifs. Analyser tests et scripts sauf exclusion.

Exclusions par nom de dossier, à toute profondeur : .git, .hg, .svn, .venv,
venv, __pycache__, .tox, .nox, .pytest_cache, .mypy_cache, .ruff_cache, build,
dist, node_modules et suffixe .egg-info. Ne pas interpréter .gitignore.
Exclusions utilisateur par fnmatch.fnmatchcase sur chemins relatifs POSIX,
en documentant que * peut couvrir /. Tester les dossiers et fichiers ; pour
une exclusion de descendants, tester aussi le chemin du dossier terminé par /.

Une erreur d'accès à un sous-dossier produit un diagnostic de découverte,
status=partial et le code 1 ; continuer les autres branches. files_discovered
compte seulement les fichiers trouvés, sans estimation de fichiers manquants.
Une racine inaccessible produit une erreur fatale, code 2.
Un repository vide reste un succès avec avertissement et listes vides.

### Lecture et parsing

Lire avec tokenize.open : encodage Python déclaré, UTF-8 par défaut et BOM UTF-8.
Aucun décodage avec remplacement silencieux. Utiliser ast.parse en mode exec,
avec filename relatif, type_comments=True et optimize=0.

Convertir erreurs de lecture/décodage, SyntaxError et limites de récursion en
diagnostics par fichier. Ne pas masquer les erreurs de programmation par un
except générique au cœur du système. Une erreur mémoire globale est fatale.

Le parsing AST n'effectue pas toutes les validations sémantiques du compilateur :
un return hors fonction peut produire un AST. Le préciser dans la documentation.
Ce petit outil n'est pas un bac à sable garantissant la survie de CPython face à
des sources volontairement gigantesques ou pathologiques.

Références : [tokenize.open](https://docs.python.org/3.14/library/tokenize.html#tokenize.open),
[ast.parse](https://docs.python.org/3.14/library/ast.html#ast.parse).

## 5. Résolution des modules et imports

### Racines et index

Par défaut, ROOT et ROOT/src si présent. Les --source-root explicites remplacent
ces racines ; ils désignent des dossiers internes au repository, sans lien
symbolique. Les racines effectives sont normalisées et dédupliquées.
Leur ordre ne représente pas sys.path et ne tranche aucune collision.

Un fichier dans plusieurs racines reçoit le nom relatif à la plus spécifique,
sans alias artificiel : src/shop/service.py → shop.service ;
src/shop/__init__.py → shop. Un __init__.py a pour contexte son package même.
Les ancêtres sans __init__.py peuvent former des namespaces, sans nœud fictif.

Les noms non importables, fichiers hors racines explicites et __init__.py sans
contexte identifiable restent analysés par chemin, avec module/package absents
si nécessaire. Aucun nom de package racine n'est inventé.

Conserver les candidats et vérifier les préfixes : doublons de noms, module
contre package, module non-package bloquant un descendant et collisions avec
des noms de bibliothèque standard. Ne jamais fusionner deux fichiers.

Fusionner des portions namespace de plusieurs racines seulement lorsqu'aucun
package régulier ou module incompatible ne masque ce préfixe. Exemple :
root1/acme/__init__.py et root2/acme/feature.py ne suffisent pas à affirmer
acme.feature importable. Produire un diagnostic et une résolution incertaine,
sans arête certaine vers cette cible. Ne pas simuler le chargeur runtime.

### Extraction et résolution

Parcourir l'AST sans évaluer les expressions, y compris imports sous fonctions,
conditions et TYPE_CHECKING. Utiliser un parcours explicite pour éviter que
l'extraction ajoute sa propre limite de récursion. Les alias as ne changent
pas la cible statique d'un import classique.

- import a.b : chercher le nom complet local, sans ajouter les imports implicites
  des parents par le chargeur.
- from a.b import Symbol : dépendance vers la base locale identifiée. Si la base
  est un package/namespace et a.b.Symbol est aussi un sous-module local, ajouter
  une cible candidate ; un attribut ou une réexportation peut intervenir.
- from . import sibling : rechercher dans le package courant. Dans un
  __init__.py, la base implicite égale à la source ne crée pas à elle seule de
  boucle sur soi ; le sous-module candidat reste une cible.
- from module import * : conserver la base et avertir ; ne pas développer
  __all__, les symboles ou les réexportations.

Pour un import relatif, partir du contexte de package et retirer level - 1
composants avant d'ajouter le module demandé. Dépassement ou contexte absent :
diagnostic, sans fallback absolu. Voir la [sémantique Python des imports relatifs](https://docs.python.org/3.14/reference/import.html#package-relative-imports).

Classifications : interne, namespace interne sans fichier, bibliothèque standard
probable, externe ou absente, non résolue, ambiguë, dynamique. La présence du
préfixe dans sys.stdlib_module_names ne valide pas chaque sous-module. Les
collisions locales avec la bibliothèque standard restent ambiguës.
Aucune inspection des dépendances installées, du PYTHONPATH ou des import hooks.

Détecter les appels syntaxiques directs à __import__ et importlib.import_module
comme indices dynamiques. Même un argument littéral ne crée pas d'arête résolue.
Documenter les limites : alias, rebinding, wrappers, réexportations, mutations
de sys.path, modules natifs et contenus ZIP non analysés.

## 6. Graphe, cycles et métriques

### Graphe et Tarjan

Un nœud par fichier découvert, identifié par chemin, même si le parsing échoue.
Arête A → B : référence statique dans A vers le fichier B. Une arête unique par
couple, toutes les occurrences gardées comme provenance. Une référence certaine
suffit à rendre l'arête certaine ; les provenances candidates restent visibles.
Les cibles ambiguës ne deviennent pas des arêtes certaines. Aucun nœud externe.

Tarjan itératif avec piles explicites. Une composante de plusieurs nœuds ou un
singleton avec boucle sur soi est cyclique. Pour chaque composante : membres
triés, un témoin fermé réel et indicateur contains_candidate_edges portant sur
la composante entière. Cet indicateur ne prouve pas que tout cycle de la
composante dépend d'une candidate.

Chercher le témoin par DFS itératif dans la composante avec voisins triés et
reconstruction d'une arête de retour. Canoniser sa rotation sans inverser les
arêtes orientées. Ne pas afficher la liste triée des membres comme un chemin.
Ne pas énumérer tous les cycles élémentaires : leur nombre peut être exponentiel.
Parler de cycles statiques potentiels, jamais d'échecs runtime garantis.

### Couplage

Sur les voisins internes distincts, candidates comprises, hors référence à soi :
fan_in, fan_out et coupling = fan_in + fan_out. Couplage élevé dès 10.
Identifier les contributions candidates. Les imports externes ne gonflent pas
ce score. En échec de parsing : fan_out et coupling indisponibles ; fan_in
observé reste possible. Les comptes restent ceux du graphe statique observé,
particulièrement lorsque l'analyse est partielle.

### Complexité structurelle

Mesurer les occurrences AST, les points de décision et la profondeur maximale.
Ne pas appeler cette heuristique une complexité cyclomatique complète.

Décisions : +1 pour If, IfExp, For, AsyncFor, While, ExceptHandler, match_case ;
+1 par générateur de compréhension et par filtre ; len(values) - 1 pour BoolOp.
Agrégation au fichier, y compris fonctions imbriquées, chaque occurrence une fois.

Profondeur : +1 pour If, For, AsyncFor, While, Try, TryStar, With, AsyncWith,
Match. À l'entrée d'une fonction, fonction async, classe ou lambda, remettre la
profondeur locale à zéro et conserver le maximum du fichier. Les elif suivent
leur représentation AST. Les définitions ne gonflent pas elles-mêmes la profondeur.

Signaler decision_points >= 20 ou max_nesting_depth >= 5. Nombre AST descriptif,
sans seuil. Valeurs indisponibles en échec de parsing. Constantes documentées,
sans score composite ni options de réglage pour cette version.

## 7. Rapports et reproductibilité

Terminal : périmètre, compteurs, erreurs de traitement, composantes et témoins,
dix premiers couplages, dix premières complexités, limites et compteurs de
résolution. Aucun retrait silencieux des diagnostics d'erreur. Les chemins et
noms sont rendus comme texte, sans interprétation de markup Rich.
Les tests de présentation fixent la largeur à 100 et désactivent les couleurs.
Le JSON conserve tous les résultats, pas seulement les classements affichés.

| Champ JSON | Contrat initial |
| --- | --- |
| schema_version | "1.0" |
| tool | Nom, version de l'outil, version Python |
| status | complete ou partial, selon les erreurs de traitement |
| config | Racines relatives, exclusions et seuils effectifs |
| summary | files_discovered, files_parsed, files_failed, discovery_errors, internal_edges, cyclic_components, high_coupling_modules, high_complexity_files, diagnostic_counts par sévérité |
| modules | Identifiants, noms éventuels, état de parsing et métriques |
| imports | Références, classifications, cibles et justifications |
| edges | Source, cible, certitude, provenances |
| cycles | Membres, témoin et contains_candidate_edges |
| diagnostics | Codes, sévérités, chemins, positions éventuelles, messages |

files_failed compte les échecs de traitement de fichiers découverts ; les erreurs
de découverte ont leur compteur distinct. complete signifie que le périmètre
retenu a pu être traité, pas que tous les imports ont été résolus. Une erreur de
traitement rend le rapport partial, même si les autres fichiers sont valides.

Ordre canonique : modules par identifiant, imports par fichier/position/référence,
arêtes par source/cible, diagnostics par chemin/position/code/message,
composantes par membres triés. Classements par score décroissant puis identifiant.
Exclusions et racines normalisées, dédupliquées et triées dans la configuration.

JSON UTF-8, sort_keys=True, indent=2, ensure_ascii=False et saut de ligne final.
Aucun timestamp, durée, chemin absolu/temporaire ou set sérialisé. Messages stables
sans recopier les chemins absolus des exceptions système. À sources, options,
versions et résultats d'accès disque identiques : mêmes octets JSON.

Sérialiser entièrement avant l'export. Écrire dans un temporaire du dossier de
destination, puis remplacer atomiquement. Refuser une destination égale à une
source analysée ou un lien symbolique. Nettoyer les temporaires sur échec.

## 8. Complexité algorithmique

P = entrées visitées ; F = fichiers retenus ; S = volume source ; A = occurrences
AST ; I = références d'import (alias inclus) ; E = arêtes distinctes ; D = longueur
maximale des noms/chemins manipulés ; R = nombre de racines d'import sélectionnées.

| Étape | Temps |
| --- | --- |
| Découverte et ordre canonique | O(P log P), borne supérieure |
| Lecture, parsing, parcours AST | O(S + A) usuel, sous limites CPython |
| Index et résolution | O(F × R × D + (F + I) × D² + E), borne incluant sélection des racines et construction des préfixes |
| Tarjan | O(F + E) |
| Témoins des composantes disjointes | O(F + E) au total, hors tri |
| Couplage | O(F + E) |
| Tri du rapport et des voisins | O((F + I + E) log(F + I + E)), borne supérieure |
| Sérialisation | Linéaire dans la taille du document |

Mémoire : un seul source/AST à la fois, plus index, références, graphe et résultats.
Borne O(P + Bmax + Amax + F × D + I + E), avec Bmax et Amax le plus grand source
et AST. Les limites du parseur ne constituent pas une garantie d'isolation.

## 9. M1 — CLI, découverte et parsing AST

**Objectif :** commande installable inventoriant et parsant le repository en
continuant après les erreurs locales. Estimation : une à deux journées.

**Modules/interfaces :** models, discovery, parsing, analysis, cli, points
d'entrée, configuration des outils et verrouillage. Livrer analyze ROOT,
--help, --version, --exclude, DiscoveryResult et ParseResult. Résumé Rich simple
des fichiers trouvés/parsés/en échec, des erreurs de découverte et diagnostics.

**Algorithmes :** parcours itératif trié, exclusions, lecture des encodages et
parsing fichier par fichier. Implémenter les codes 0/1/2 et la distinction
racine inaccessible contre sous-dossier inaccessible.

**Tests sur fichiers temporaires :**

- Repository et fichier vides ; arborescences imbriquées et exclusions.
- Ordres différents de création, espaces et Unicode dans les chemins.
- UTF-8, BOM, Latin-1 déclaré, codec inconnu, bytes invalides, conflit BOM/codec.
- Syntaxe/indentation invalides, octets nuls, erreur locale suivie d'un bon fichier.
- Fichier disparu ou illisible pendant le parcours ; sous-dossier inaccessible
  avec branche sœur valide et compteurs sans nombre de fichiers manquants inventé.
- Racine absente, fichier au lieu de dossier, racine inaccessible et exclusions.
- Liens symboliques de fichiers, dossiers et boucle de liens, sans parcours.
- Syntaxe 3.14, notamment t-strings ; limite entre parsing et validation sémantique.
- Source avec effet de bord et sentinelle : aucune exécution ni sentinelle créée.

Pour permissions difficiles à reproduire, compléter les vrais fichiers par une
simulation ciblée d'OSError. Un problème de plateforme/setup n'est jamais Red.

**Acceptation :** installation vierge réussie, points d'entrée fonctionnels,
codes conformes, continuité après erreurs locales, ordre déterministe, aucune
exécution cible, pytest/Ruff/mypy verts, preuves TDD et review indépendante sans
finding bloquant. Pas de graphe, JSON ou métriques avancées anticipés.

## 10. M2 — Imports, résolution et cycles

**Objectif :** graphe justifié avec ambiguïtés explicites. Deux à trois journées.

**Modules/interfaces :** indexing, imports, graph ; modèles/orchestration enrichis,
--source-root, classifications, arêtes et provenances, CycleGroup. Le terminal
ajoute les compteurs nœuds/arêtes et les groupes cycliques, sans livrer le rapport
complet prévu en M3.

**Algorithmes :** index multivalué avec contrôle des préfixes, résolution relative,
déduplication, Tarjan et témoins itératifs.

**Tests :**

- Projets plats, src, racines multiples et racines imbriquées.
- Packages réguliers, namespaces simples et portions réparties entre racines.
- Package régulier masquant une portion namespace, module bloquant un descendant,
  doublons de noms et collisions avec la bibliothèque standard.
- Permutation des options source-root sans changement de résolution.
- Alias, imports multiples, imports dans fonctions/conditions/TYPE_CHECKING.
- from . import sibling, from ..package import module, imports depuis __init__.py,
  dépassement du package racine et absence de contexte.
- Symbole contre sous-module candidat, étoile, externe absent, indices dynamiques.
- Cible locale invalide syntaxiquement conservée dans l'index et le graphe.
- Graphe vide, DAG, singleton auto-importé, cycles de deux/trois nœuds,
  composantes disjointes et cycles qui se recouvrent.
- Chaîne de 3 000 nœuds sans RecursionError.
- Tous les graphes orientés de trois nœuds comparés à un oracle indépendant de
  joignabilité mutuelle ; chaque transition d'un témoin vérifiée dans les arêtes.

**Acceptation :** aucune résolution arbitraire ou import runtime, provenance
complète, pas de nœud externe fictif, cycles valides et déterministes, limites
affichées, régression M1 et qualité vertes, preuves TDD et review indépendante.

## 11. M3 — Rapports, tests avancés, documentation et CI

**Objectif :** outil démontrable et rapports stables. Estimation : deux journées.

**Modules/interfaces :** metrics, reporting, --format, --output, contrat JSON 1.0,
rapport Rich complet, exemples, README et CI. Calculer les métriques selon les
règles des sections précédentes ; aucune nouvelle règle de résolution.

**Tests :**

- Seuils de couplage 9/10/11 ; doublons et boucles sur soi sans gonflement.
- Valeurs structurelles calculées manuellement : classes/fonctions imbriquées,
  async, compréhensions, match, try/except*, booléens et elif.
- Métriques indisponibles pour fichiers invalides, candidats identifiables.
- JSON vide/complet/partiel, Unicode, contrat de champs, absence d'ANSI/parasites.
- Export impossible, destination dossier, protection des sources/liens,
  remplacement atomique et nettoyage d'un export échoué.
- Rendu terminal à largeur 100 sans couleur ; assertions sur contenu utile.
- Même repository déplacé : JSON identiques ; processus avec PYTHONHASHSEED=1
  puis 2 : mêmes octets. Les options et versions restent identiques.
- Repository synthétique de 200 modules ; véritable CLI installée en sous-processus.

Utiliser pytest tmp_path et typer.testing.CliRunner, complétés par l'invocation
du point d'entrée installé. Ne jamais importer les projets synthétiques.
Éviter les snapshots massifs de décoration terminal ; le contrat JSON, lui,
est une interface utilisateur à vérifier.

**README anglais :** installation vierge, terminal/JSON, racines d'import, exemple
cyclique sur examples/demo_project explicitement synthétique, analyse du code de
l'outil lui-même, extraits issus d'exécutions réelles au commit documenté,
interprétation des métriques/codes, limites, complexités, commandes développeur.
Aucun résultat ni benchmark inventé. Pas de dépendance à un outil de capture.

**CI :** GitHub Actions sur PR et main, Ubuntu, CPython 3.14.6. Installer le
verrouillage puis le projet avec --no-deps --no-build-isolation. Exécuter :

```console
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
python -m pytest -ra
```

Construire une wheel avec pip wheel --no-deps --no-build-isolation et vérifier
son point d'entrée dans un environnement propre avec les dépendances runtime
verrouillées. Pas de publication PyPI automatique ni de secrets requis.

**Acceptation :** tous les contrats et scénarios passent, aucun skip obligatoire
inexpliqué, reproductibilité démontrée, README rejouable, CI requise verte sur le
commit courant, review indépendante approuvée, aucune extension de périmètre.

## 12. TDD, Git et clôture

Pour chaque comportement/correction : test d'abord, Red comportemental observé
avant le code, minimum Green, Refactor puis régression complète disponible.
Un problème d'installation, collecte ou import de setup n'est pas un Red valide.
Ne pas inventer de Red rétrospectif ou affaiblir les tests. La documentation et
le setup seuls ne justifient pas de faux tests comportementaux.

Tracer dans docs/evidence/m1.md, m2.md et m3.md, au jalon concerné : commandes,
tests, assertion Red, Green, Refactor, régression, passed/failed/errors/skipped
séparés et contrôles PASS/FAIL/SKIPPED. Ne pas confondre SKIPPED avec PASS.

Branches prévues : docs/technical-plan, feature/m1-cli-ast,
feature/m2-import-graph et feature/m3-reports-ci. Lors d'une autorisation future
d'initialisation, un unique commit vide sur main permet une base de PR ; aucun
développement fonctionnel sur main. L'étape documentaire présente ne crée pas Git.

Commits atomiques Conventional Commits, staging des seuls chemins de la tâche,
préservation du travail existant. Tests et minimum Green peuvent former un commit
cohérent ; la preuve Red vient de l'exécution conservée, pas d'un commit cassé.

Une PR par milestone vers main, avec comportement, tests, preuves, limites et
risques. Review par une personne ou un agent distinct de l'auteur, consignée
dans docs/reviews/m1.md, m2.md ou m3.md. Corriger les findings confirmés avec
leurs tests, puis refaire les contrôles. L'auto-review ne vaut pas indépendance.

CI non encore livrée en M1/M2 : indiquer ce statut prévu. En M3, tous les checks
requis doivent réellement passer. Ne pas inventer de distant, PR ou état CI.
Aucune fusion/auto-merge sans instruction explicite ; un jalon validé n'autorise
pas le suivant. Ne pas réécrire l'historique partagé ni faire de force-push.

## 13. Consignes, skills et risques

AGENTS.md porte les invariants communs, SOLID, TDD, Git et le routage vers trois
skills locaux : analyzer-milestone, analyzer-verification et analyzer-static-review.
Ce sont des consignes de travail, pas des plugins de l'application. Aucun script
ou ressource auxiliaire nécessaire à ces skills d'instructions. Ne pas modifier
les skills personnels. Valider noms, frontmatter et liens lors de leur création.

| Risque | Réponse retenue |
| --- | --- |
| Architecture trop lourde | Fonctions, dataclasses, abstractions justifiées seulement |
| Exécution accidentelle | Index de fichiers uniquement et tests avec sentinelles |
| Résolution dynamique impossible | Candidats, diagnostics et limites explicites |
| Faux cycle runtime garanti | Références statiques, provenance et certitude affichées |
| Explosion du nombre de cycles | Une composante et un témoin, pas tous les cycles |
| Scores opaques | Règles et seuils simples, exemples calculés manuellement |
| Variations d'environnement | Aucun examen des packages installés, sorties normalisées |
| Erreurs cachées | Rapport partiel, compteurs exacts et métriques indisponibles |
| Dérive du README | Exemples réellement exécutés et vérifiés en M3 |

Les limites assumées restent les comportements dynamiques de Python, les
réexportations et l'écart entre graphe statique et déroulement réel des imports.
