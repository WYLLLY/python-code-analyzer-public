"""Coordinate discovery and parsing without retaining ASTs in reports."""

from dataclasses import replace
from pathlib import Path

from python_code_analyzer.discovery import discover_files
from python_code_analyzer.graph import build_graph, find_cycles
from python_code_analyzer.imports import extract_imports, resolve_imports
from python_code_analyzer.indexing import build_module_index, source_roots_for
from python_code_analyzer.metrics import measure_coupling, measure_structure
from python_code_analyzer.models import (
    AnalysisError,
    AnalysisOptions,
    AnalysisReport,
    Diagnostic,
    FileAnalysis,
    ImportReference,
)
from python_code_analyzer.parsing import parse_file

_DEFAULT_OPTIONS = AnalysisOptions()


def analyze(root: Path, options: AnalysisOptions = _DEFAULT_OPTIONS) -> AnalysisReport:
    if any(n is not None and n < 1 for n in (options.max_files, options.max_references)):
        raise AnalysisError("Analysis limits must be positive.")
    discovery = discover_files(root, options.excludes, max_files=options.max_files)
    roots = source_roots_for(discovery.root, options.source_roots)
    index = build_module_index(discovery.sources, roots)
    diagnostics = list(discovery.diagnostics)
    diagnostics.extend(index.diagnostics)
    files: list[FileAnalysis] = []
    references: list[ImportReference] = []
    reference_budget_exceeded = False
    for source in discovery.sources:
        parsed = parse_file(source)
        context = index.by_id[source.id]
        files.append(
            FileAnalysis(
                source,
                parsed.tree is not None,
                context.name,
                context.package,
                structure=measure_structure(parsed.tree) if parsed.tree is not None else None,
            )
        )
        diagnostics.extend(parsed.diagnostics)
        if parsed.tree is not None and not reference_budget_exceeded:
            found = extract_imports(source, parsed.tree)
            available = options.max_references
            if available is not None and len(references) + len(found) > available:
                found = found[: available - len(references)]
                reference_budget_exceeded = True
                diagnostics.append(
                    Diagnostic(
                        "reference_budget_exceeded",
                        "error",
                        source.id,
                        "Import reference limit reached. Dependency analysis is incomplete.",
                    )
                )
            references.extend(found)
        del parsed  # Release this AST before parsing the next source.

    resolutions = resolve_imports(tuple(references), index)
    diagnostics.extend(resolutions.diagnostics)
    graph = build_graph(discovery.sources, resolutions)
    couplings = measure_coupling(tuple(files), graph)
    files = [replace(file, coupling=couplings[file.source.id]) for file in files]
    partial = any(d.severity == "error" for d in diagnostics)
    if not files and not partial:
        diagnostics.append(
            Diagnostic(
                "no_python_files",
                "warning",
                ".",
                "No Python source files were found.",
            )
        )
    parsed_count = sum(file.parsed for file in files)
    return AnalysisReport(
        root=discovery.root,
        files=tuple(files),
        diagnostics=tuple(
            sorted(
                diagnostics,
                key=lambda d: (d.path, d.line or 0, d.column_utf8 or 0, d.code, d.message),
            )
        ),
        files_discovered=len(files),
        files_parsed=parsed_count,
        files_failed=len(files) - parsed_count,
        discovery_errors=sum(d.code == "discovery_error" for d in discovery.diagnostics),
        status="partial" if partial else "complete",
        source_roots=tuple(path.relative_to(discovery.root).as_posix() for path in roots),
        imports=resolutions.imports,
        graph=graph,
        cycles=find_cycles(graph),
        excludes=tuple(sorted(set(options.excludes))),
    )
