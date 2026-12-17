"""Data shared by discovery, parsing and presentation."""

import ast
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: Literal["info", "warning", "error"]
    path: str
    message: str
    line: int | None = None
    column_utf8: int | None = None


@dataclass(frozen=True)
class SourceFile:
    id: str
    path: Path


@dataclass(frozen=True)
class DiscoveryResult:
    root: Path
    sources: tuple[SourceFile, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True)
class ParseResult:
    source: SourceFile
    tree: ast.Module | None = None
    diagnostics: tuple[Diagnostic, ...] = ()


class AnalysisError(Exception):
    """A fatal input or discovery error suitable for CLI presentation."""


@dataclass(frozen=True)
class AnalysisOptions:
    excludes: tuple[str, ...] = ()
    source_roots: tuple[Path, ...] = ()
    max_files: int | None = None
    max_references: int | None = None


@dataclass(frozen=True)
class FileAnalysis:
    source: SourceFile
    parsed: bool
    module_name: str | None = None
    package: str | None = None
    structure: StructuralMetrics | None = None
    coupling: CouplingMetrics | None = None


@dataclass(frozen=True)
class StructuralMetrics:
    ast_nodes: int = 0
    decision_points: int = 0
    max_nesting_depth: int = 0
    high_complexity: bool = False


@dataclass(frozen=True)
class CouplingMetrics:
    fan_in: int = 0
    fan_out: int | None = 0
    coupling: int | None = 0
    candidate_fan_in: int = 0
    candidate_fan_out: int | None = 0
    high_coupling: bool = False


@dataclass(frozen=True)
class ModuleInfo:
    source: SourceFile
    name: str | None
    package: str | None
    is_package: bool
    source_root: Path | None


@dataclass(frozen=True)
class ModuleIndex:
    modules: tuple[ModuleInfo, ...] = ()
    by_name: Mapping[str, tuple[ModuleInfo, ...]] = field(default_factory=dict)
    by_id: Mapping[str, ModuleInfo] = field(default_factory=dict)
    namespaces: frozenset[str] = frozenset()
    ambiguous: frozenset[str] = frozenset()
    diagnostics: tuple[Diagnostic, ...] = ()


type Certainty = Literal["certain", "candidate"]
type ImportClassification = Literal[
    "internal", "namespace", "stdlib", "external", "unresolved", "ambiguous", "dynamic"
]


@dataclass(frozen=True)
class ImportReference:
    source_id: str
    kind: Literal["import", "from", "dynamic"]
    module: str | None
    names: tuple[str, ...]
    level: int
    line: int
    column_utf8: int


@dataclass(frozen=True)
class ImportTarget:
    target_id: str
    certainty: Certainty


@dataclass(frozen=True)
class ResolvedImport:
    reference: ImportReference
    requested: str
    classification: ImportClassification
    targets: tuple[ImportTarget, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class ResolutionResult:
    imports: tuple[ResolvedImport, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True)
class EdgeProvenance:
    reference: ImportReference
    certainty: Certainty


@dataclass(frozen=True)
class DependencyEdge:
    source: str
    target: str
    certainty: Certainty
    provenances: tuple[EdgeProvenance, ...] = ()


@dataclass(frozen=True)
class DependencyGraph:
    nodes: tuple[str, ...] = ()
    edges: tuple[DependencyEdge, ...] = ()


@dataclass(frozen=True)
class CycleGroup:
    members: tuple[str, ...]
    witness: tuple[str, ...]
    contains_candidate_edges: bool


@dataclass(frozen=True)
class AnalysisReport:
    root: Path
    files: tuple[FileAnalysis, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()
    files_discovered: int = 0
    files_parsed: int = 0
    files_failed: int = 0
    discovery_errors: int = 0
    status: Literal["complete", "partial"] = "complete"
    source_roots: tuple[str, ...] = ()
    imports: tuple[ResolvedImport, ...] = ()
    graph: DependencyGraph = field(default_factory=DependencyGraph)
    cycles: tuple[CycleGroup, ...] = ()
    excludes: tuple[str, ...] = ()
