"""Explicit structural heuristics and observed internal coupling."""

import ast

from python_code_analyzer.models import (
    CouplingMetrics,
    DependencyGraph,
    FileAnalysis,
    StructuralMetrics,
)

COUPLING_THRESHOLD = 10
DECISION_THRESHOLD = 20
NESTING_THRESHOLD = 5


def measure_structure(tree: ast.Module) -> StructuralMetrics:
    """Count AST occurrences and documented decisions; reset depth at scopes."""
    controls = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.Try,
        ast.TryStar,
        ast.With,
        ast.AsyncWith,
        ast.Match,
    )
    scopes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    decisions = (
        ast.If,
        ast.IfExp,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.ExceptHandler,
        ast.match_case,
    )
    node_count = decision_count = max_depth = 0
    pending: list[tuple[ast.AST, int]] = [(tree, 0)]
    while pending:
        node, depth = pending.pop()
        node_count += 1
        if isinstance(node, scopes):
            depth = 0
        if isinstance(node, controls):
            depth += 1
            max_depth = max(max_depth, depth)
        if isinstance(node, decisions):
            decision_count += 1
        elif isinstance(node, ast.BoolOp):
            decision_count += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            decision_count += 1 + len(node.ifs)
        pending.extend((child, depth) for child in ast.iter_child_nodes(node))
    return StructuralMetrics(
        node_count,
        decision_count,
        max_depth,
        decision_count >= DECISION_THRESHOLD or max_depth >= NESTING_THRESHOLD,
    )


def measure_coupling(
    files: tuple[FileAnalysis, ...], graph: DependencyGraph
) -> dict[str, CouplingMetrics]:
    incoming: dict[str, set[str]] = {file.source.id: set() for file in files}
    outgoing: dict[str, set[str]] = {file.source.id: set() for file in files}
    candidate_in: dict[str, set[str]] = {file.source.id: set() for file in files}
    candidate_out: dict[str, set[str]] = {file.source.id: set() for file in files}
    for edge in graph.edges:
        if edge.source == edge.target:
            continue
        incoming[edge.target].add(edge.source)
        outgoing[edge.source].add(edge.target)
        if edge.certainty == "candidate":
            candidate_in[edge.target].add(edge.source)
            candidate_out[edge.source].add(edge.target)
    metrics = {}
    for file in files:
        name = file.source.id
        fan_in = len(incoming[name])
        fan_out = len(outgoing[name]) if file.parsed else None
        coupling = fan_in + fan_out if fan_out is not None else None
        metrics[name] = CouplingMetrics(
            fan_in,
            fan_out,
            coupling,
            len(candidate_in[name]),
            len(candidate_out[name]) if file.parsed else None,
            coupling is not None and coupling >= COUPLING_THRESHOLD,
        )
    return metrics
