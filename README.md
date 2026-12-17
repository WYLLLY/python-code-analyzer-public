# Python Code Analyzer

A small static-analysis CLI for Python repositories. Version **0.3.0**
covers discovery, import graphs, structural metrics and deterministic JSON export.

The CLI recursively discovers `.py` files, reads Python source encodings, builds
ASTs, resolves static imports against a filesystem index and detects cyclic
components without importing or executing the target code. It reports observed
internal coupling, explicit structural heuristics and deterministic JSON, with
an atomic file export. No web backend, database, frontend, plugin system or LSP.

## Install

Use CPython 3.14 (reference environment: 3.14.6):

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip==26.2
python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
python -m pip install --no-deps --no-build-isolation -e .
```

The development lock pins the build tools and includes SHA-256 hashes for
supported Python 3.14 wheels. Only Typer and Rich are direct runtime dependencies.

## Run

```sh
pyanalyzer --help
pyanalyzer --version
pyanalyzer analyze .
pyanalyzer analyze ./repository --exclude "tests/*" --exclude "generated/*"
pyanalyzer analyze ./repository --source-root src
pyanalyzer analyze ./repository --source-root . --source-root src
pyanalyzer analyze ./repository --format json
pyanalyzer analyze ./repository --format json --output analysis.json
python -m python_code_analyzer analyze ./repository
```

Paths in results are relative to the analysis root. Exclusion patterns use
case-sensitive `fnmatch` against POSIX paths: `*` can include `/`. The CLI ignores
common environment/build/cache directories at every depth. `.gitignore` is not
interpreted. Tests and scripts are included unless explicitly excluded.

Symbolic links are reported and not followed; a symbolic analysis root is
rejected. Inaccessible nested directories and malformed sources produce a partial
report while accessible siblings are still processed. An inaccessible directory
does not contribute an invented count of missing files.

| Exit code | Meaning |
| --- | --- |
| 0 | All selected files processed; informational messages/warnings are possible |
| 1 | Partial result: discovery, read, encoding or parsing error |
| 2 | Invalid input, unavailable root or fatal failure |

AST parsing does not perform all compiler scoping checks: for example, a top-level
`return` can produce an AST. The target project's dependencies need not be installed.
This tool is not a resource-isolation sandbox for intentionally pathological input.

## Static import graph

Default import roots are the repository directory and its real `src` directory,
if present. Repeated `--source-root` options replace those defaults; they must
remain inside the repository and cannot contain symbolic links. Their order is
not a `sys.path` precedence rule. A file under overlapping roots receives its
identity from the most specific root. Files outside explicit roots remain
analyzed and can resolve absolute imports; their own relative context is unknown.

Regular packages and simple namespace portions are recognized. Duplicate module
names, incompatible module/package prefixes, regular packages masking namespace
portions across roots and local standard-library name collisions remain explicit
ambiguities. The tool never chooses a winner from traversal order.

Edges represent explicit static references, including imports inside functions,
conditions and `TYPE_CHECKING`. A `from` import can produce both a certain base
reference and a candidate submodule reference; exported attributes are not
evaluated. Star imports are not expanded. Implicit parent-package loader imports
are not graph edges. External modules are classified without inspecting installed
dependencies. Direct dynamic import calls are hints only; aliases, rebinding,
wrappers, re-exports and runtime path mutations are not resolved.

The CLI reports strongly connected components with a real closed witness and
marks components containing candidate edges. These are static cycles, not a
guarantee of runtime failure. Only one witness per component is produced.

Example from running `pyanalyzer analyze src --format json` on this version's own
sources (summary excerpt; metric flags are advisory, not defect verdicts):

```text
Status: complete
Files discovered: 12
Files parsed: 12
Files failed: 0
Discovery errors: 0
Graph nodes: 12
Internal edges: 21
Cyclic components: 0
High coupling modules: 0
High complexity files: 6
```

External Typer/Rich imports produce warnings even though those libraries are
installed: the analyzer intentionally does not inspect the runtime environment.
Unresolved or ambiguous imports are warnings; read/parsing failures still make
the overall report partial. The graph remains incomplete when files fail or
references cannot be resolved; absence of a reported cycle is not a global proof.

Tarjan and witness traversal use explicit stacks and take `O(V + E)` excluding
ordering. No elementary-cycle enumeration or graph library is required. Source
root selection and module-prefix processing have their own costs, detailed in
the technical plan.

## Metrics and report contract

Coupling is the sum of distinct internal incoming and outgoing neighbors,
excluding self references. Candidate contributions remain visible; external
dependencies do not inflate the score. Coupling is high at **10**. If parsing
fails, outgoing degree and total coupling are unknown (`null`), while observed
incoming degree remains available. Counts may be incomplete after other failures.

Structural metrics count AST node occurrences, documented decision points and
maximum control nesting. Function/class/lambda scopes reset nesting; `elif`
follows its nested AST form. A file is flagged at **20 decision points** or
**depth 5**. Decisions include if/conditional expressions, loops, handlers,
match cases, comprehension generators/filters and boolean alternatives. This
file-level heuristic is not full cyclomatic complexity or a bug prediction.

The terminal keeps the complete inventory/errors and shows the top ten coupling
and structure entries. Coupling sorts descending then by path; structure sorts
by decisions, then depth, then path. JSON keeps all entries and uses schema
version **1.0** independently of the tool version.

JSON top-level fields: `schema_version`, `tool`, `status`, `config`, `summary`,
`modules`, `imports`, `edges`, `cycles`, `diagnostics`. Modules expose
`metrics.structure` and `metrics.coupling`; imports/edges retain source positions,
certainty and provenance. Config records effective roots, deduplicated exclusions
and thresholds. Processing completeness is separate from resolution certainty.

JSON is UTF-8, indented, sorted by key and terminated by one newline. Normalized
relative paths, stable ordering and the absence of timestamps/durations keep
results byte-identical for identical sources, options, versions and I/O outcomes.
Python/tool versions are recorded. Literal Unicode remains readable; unpaired
surrogates in Python literals are escaped safely. Terminal layout can depend on
width and color settings; JSON never contains terminal decoration.

`--output` requires `--format json`. Serialization completes before a temporary
file is written in the destination directory and atomically replaces the previous
report. Source files and symbolic destinations are protected; the parent directory
must exist. JSON stdout contains only the document. File export leaves stdout
empty and prints its confirmation on stderr. Partial reports are exportable and
retain exit code 1; fatal input/export errors return 2 without a fake JSON report.

## Reproduce the demonstration

`examples/demo_project` is a **synthetic fixture**, never imported by the analyzer.
It deliberately contains a two-module cycle, a hub, a repetitive function and
dynamic/external import examples. Its missing vendor package is not required.

```sh
pyanalyzer analyze examples/demo_project
pyanalyzer analyze examples/demo_project --format json --output /tmp/python-code-analyzer-demo.json
```

Excerpt captured from the actual CLI run and checked by an integration test:

```text
Status: complete
Files discovered: 11
Files parsed: 11
Files failed: 0
Discovery errors: 0
Graph nodes: 11
Internal edges: 12
Cyclic components: 1
High coupling modules: 1
High complexity files: 1
```

The reported witness is `demo/a.py -> demo/b.py -> demo/a.py`. Warnings explicitly
identify `optional_vendor`, the dynamic call and nine candidate from-imports.
The full terminal output includes metric tables; the exported document contains
the complete graph and eleven warning diagnostics.

## Development

```sh
python -m pytest -ra
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
```

Tests create synthetic repositories in temporary directories; they never import
those target repositories. OS failures that cannot be reproduced reliably use
scoped fault injection alongside real files.

See the [technical plan](docs/technical-plan.md), [verification summary](docs/verification.md),
and [repository instructions](AGENTS.md).

GitHub Actions runs on PRs and `main` under Ubuntu/CPython 3.14.6. It checks lint,
format, strict typing, the complete test suite, wheel construction, installation
into a clean environment, the same suite against that wheel and the JSON demo.
Actions are pinned to identified commits. No PyPI publication is configured.

Each Python source is capped at 2 MiB before decoding and AST parsing. Files
above the cap are reported as skipped errors, not silently truncated. The
analyzer is an offline CLI for working trees you can read; it is not an
isolation boundary for workspaces edited by other users.

Use `--max-files N` and `--max-references N` to cap discovered Python files and retained
references. Crossing a cap yields a partial report (exit 1). The file counts describe
the inspected subset and the graph can omit edges. These limits do not cap peak RSS.
See the [reproducible synthetic RSS comparison](docs/evidence/peak-rss.md) for
measured wide, sparse and dense inputs and the remaining memory limits.
