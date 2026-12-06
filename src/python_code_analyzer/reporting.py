"""Terminal presentation, deterministic JSON and explicit report export."""

import json
import os
import platform
import tempfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.text import Text

from python_code_analyzer import __version__
from python_code_analyzer.metrics import COUPLING_THRESHOLD, DECISION_THRESHOLD, NESTING_THRESHOLD
from python_code_analyzer.models import AnalysisError, AnalysisReport, FileAnalysis


def _summary(report: AnalysisReport) -> dict[str, object]:
    counts = Counter(d.severity for d in report.diagnostics)
    return {
        "files_discovered": report.files_discovered,
        "files_parsed": report.files_parsed,
        "files_failed": report.files_failed,
        "discovery_errors": report.discovery_errors,
        "graph_nodes": len(report.graph.nodes),
        "internal_edges": len(report.graph.edges),
        "cyclic_components": len(report.cycles),
        "high_coupling_modules": sum(
            bool(f.coupling and f.coupling.high_coupling) for f in report.files
        ),
        "high_complexity_files": sum(
            bool(f.structure and f.structure.high_complexity) for f in report.files
        ),
        "diagnostic_counts": {
            severity: counts[severity] for severity in ("error", "warning", "info")
        },
    }


def to_json(report: AnalysisReport) -> str:
    """Serialize only portable facts, never SourceFile.path or AnalysisReport.root."""
    payload = {
        "schema_version": "1.0",
        "tool": {
            "name": "python-code-analyzer",
            "version": __version__,
            "python_version": platform.python_version(),
        },
        "status": report.status,
        "config": {
            "source_roots": sorted(set(report.source_roots)),
            "excludes": sorted(set(report.excludes)),
            "thresholds": {
                "coupling": COUPLING_THRESHOLD,
                "decision_points": DECISION_THRESHOLD,
                "max_nesting_depth": NESTING_THRESHOLD,
            },
        },
        "summary": _summary(report),
        "modules": [
            {
                "id": f.source.id,
                "module_name": f.module_name,
                "package": f.package,
                "parse_status": "parsed" if f.parsed else "failed",
                "metrics": {
                    "structure": asdict(f.structure) if f.structure else None,
                    "coupling": asdict(f.coupling) if f.coupling else None,
                },
            }
            for f in sorted(report.files, key=lambda f: f.source.id)
        ],
        "imports": [asdict(item) for item in report.imports],
        "edges": [asdict(edge) for edge in report.graph.edges],
        "cycles": [asdict(cycle) for cycle in report.cycles],
        "diagnostics": [asdict(diagnostic) for diagnostic in report.diagnostics],
    }
    text = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    # Valid Unicode stays readable; lone surrogates from Python literals remain
    # lossless JSON escapes instead of making a UTF-8 report impossible to write.
    return text.encode("utf-8", errors="backslashreplace").decode("utf-8")


def export_json(report: AnalysisReport, destination: Path) -> None:
    """Serialize first, replace atomically, and preserve sources on any failure."""
    text = to_json(report)
    temporary: Path | None = None
    try:
        resolved = destination.resolve()
        if destination.is_symlink():
            raise AnalysisError("Output must not replace a symbolic link.")
        if any(resolved == file.source.path.resolve() for file in report.files):
            raise AnalysisError("Output must not replace an analyzed source file.")
        try:
            destination_stat = destination.stat()
        except FileNotFoundError:
            destination_stat = None
        if destination_stat is not None:
            for file in report.files:
                try:
                    source_stat = file.source.path.stat()
                except FileNotFoundError:
                    continue
                if (source_stat.st_dev, source_stat.st_ino) == (
                    destination_stat.st_dev,
                    destination_stat.st_ino,
                ):
                    raise AnalysisError("Output must not replace an analyzed source file or alias.")
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".pyanalyzer-",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        os.replace(temporary, destination)
    except (OSError, RuntimeError) as exc:
        raise AnalysisError("JSON report could not be written.") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _coupling_key(file: FileAnalysis) -> tuple[int, str]:
    metric = file.coupling
    return (-(metric.coupling or 0) if metric else 0, file.source.id)


def _structure_key(file: FileAnalysis) -> tuple[int, int, str]:
    metric = file.structure
    return (
        (-metric.decision_points, -metric.max_nesting_depth, file.source.id)
        if metric
        else (0, 0, file.source.id)
    )


def render_text(report: AnalysisReport, console: Console | None = None) -> None:
    console = console if console is not None else Console(highlight=False)
    console.print(Text("Python Code Analyzer", style="bold"))
    summary = _summary(report)
    console.print(Text(f"Status: {report.status}"))
    for label, key in (
        ("Files discovered", "files_discovered"),
        ("Files parsed", "files_parsed"),
        ("Files failed", "files_failed"),
        ("Discovery errors", "discovery_errors"),
        ("Graph nodes", "graph_nodes"),
        ("Internal edges", "internal_edges"),
        ("Cyclic components", "cyclic_components"),
        ("High coupling modules", "high_coupling_modules"),
        ("High complexity files", "high_complexity_files"),
    ):
        console.print(Text(f"{label}: {summary[key]}"))
    for file in report.files:
        state = "PARSED" if file.parsed else "FAILED"
        console.print(Text(f"{state} {file.source.id}"))
    for diagnostic in report.diagnostics:
        position = f":{diagnostic.line}" if diagnostic.line is not None else ""
        console.print(
            Text(
                f"{diagnostic.severity.upper()} {diagnostic.code} "
                f"{diagnostic.path}{position}: {diagnostic.message}"
            )
        )
    for cycle in report.cycles:
        console.print(Text("Static cycle group: " + ", ".join(cycle.members)))
        console.print(Text("Witness: " + " -> ".join(cycle.witness)))
        if cycle.contains_candidate_edges:
            console.print(Text("Component includes candidate edges; runtime binding is uncertain."))

    coupling_table = Table(title="Coupling — Top 10")
    for label in ("File", "Fan in", "Fan out", "Coupling", "Candidate in/out", "High"):
        coupling_table.add_column(label)
    available = [f for f in report.files if f.coupling and f.coupling.coupling is not None]
    for file in sorted(available, key=_coupling_key)[:10]:
        metric = file.coupling
        assert metric is not None
        coupling_table.add_row(
            Text(file.source.id),
            str(metric.fan_in),
            str(metric.fan_out),
            str(metric.coupling),
            f"{metric.candidate_fan_in}/{metric.candidate_fan_out}",
            "yes" if metric.high_coupling else "no",
        )
    console.print(coupling_table)

    structure_table = Table(title="Structure — Top 10")
    for label in ("File", "AST nodes", "Decisions", "Depth", "High"):
        structure_table.add_column(label)
    for file in sorted((f for f in report.files if f.structure), key=_structure_key)[:10]:
        structural = file.structure
        assert structural is not None
        structure_table.add_row(
            Text(file.source.id),
            str(structural.ast_nodes),
            str(structural.decision_points),
            str(structural.max_nesting_depth),
            "yes" if structural.high_complexity else "no",
        )
    console.print(structure_table)
    console.print(
        Text("Resolution limits (counts): static references, not runtime execution guarantees.")
    )
    for classification, count in sorted(
        Counter(item.classification for item in report.imports).items()
    ):
        console.print(Text(f"{classification}: {count}"))
    console.print(
        Text(
            "External/dynamic imports, re-exports and runtime path changes may leave the graph incomplete."
        )
    )
