from pathlib import Path

import pytest

from python_code_analyzer.graph import build_graph, find_cycles
from python_code_analyzer.models import (
    DependencyEdge,
    DependencyGraph,
    ImportReference,
    ImportTarget,
    ResolutionResult,
    ResolvedImport,
    SourceFile,
)


def test_builder_keeps_all_files_deduplicates_edges_and_preserves_provenance(
    tmp_path: Path,
) -> None:
    sources = tuple(SourceFile(n, tmp_path / n) for n in ("bad.py", "b.py", "a.py"))
    first = ImportReference("a.py", "from", None, ("b",), 1, 1, 0)
    second = ImportReference("a.py", "import", None, ("b",), 0, 2, 0)
    result = ResolutionResult(
        (
            ResolvedImport(first, "b", "internal", (ImportTarget("b.py", "candidate"),)),
            ResolvedImport(second, "b", "internal", (ImportTarget("b.py", "certain"),)),
            ResolvedImport(second, "b", "internal", (ImportTarget("b.py", "certain"),)),
            ResolvedImport(second, "external", "external"),
        )
    )
    graph = build_graph(sources, result)
    assert graph.nodes == ("a.py", "b.py", "bad.py")
    assert len(graph.edges) == 1
    edge = graph.edges[0]
    assert (edge.source, edge.target, edge.certainty) == ("a.py", "b.py", "certain")
    assert [(p.reference.line, p.certainty) for p in edge.provenances] == [
        (1, "candidate"),
        (2, "certain"),
        (2, "certain"),
    ]


def test_builder_rejects_dangling_internal_target(tmp_path: Path) -> None:
    ref = ImportReference("a.py", "import", None, ("b",), 0, 1, 0)
    result = ResolutionResult(
        (ResolvedImport(ref, "b", "internal", (ImportTarget("missing.py", "certain"),)),)
    )
    with pytest.raises(ValueError, match="graph node"):
        build_graph((SourceFile("a.py", tmp_path / "a.py"),), result)


def oracle(nodes: tuple[str, ...], edges: set[tuple[str, str]]) -> set[tuple[str, ...]]:
    reachable: dict[str, set[str]] = {}
    for start in nodes:
        seen: set[str] = set()
        pending = [start]
        while pending:
            node = pending.pop()
            if node in seen:
                continue
            seen.add(node)
            pending.extend(target for source, target in edges if source == node)
        reachable[start] = seen
    components = {
        tuple(
            sorted(
                other for other in nodes if other in reachable[node] and node in reachable[other]
            )
        )
        for node in nodes
    }
    return {c for c in components if len(c) > 1 or (c[0], c[0]) in edges}


@pytest.mark.parametrize("mask", range(512))
def test_tarjan_matches_independent_reachability_for_all_three_node_graphs(mask: int) -> None:
    nodes = ("a", "b", "c")
    possibilities = [(source, target) for source in nodes for target in nodes]
    edges = {edge for i, edge in enumerate(possibilities) if mask & (1 << i)}
    graph = DependencyGraph(nodes, tuple(DependencyEdge(a, b, "certain") for a, b in sorted(edges)))
    groups = find_cycles(graph)
    assert {c.members for c in groups} == oracle(nodes, edges)
    assert list(groups) == sorted(groups, key=lambda c: c.members)
    for cycle in groups:
        assert cycle.witness[0] == cycle.witness[-1]
        assert len(cycle.witness) >= 2
        assert set(cycle.witness) <= set(cycle.members)
        assert all(pair in edges for pair in zip(cycle.witness, cycle.witness[1:], strict=False))
        assert cycle.witness[0] == min(cycle.witness)
        assert not cycle.contains_candidate_edges
    reversed_graph = DependencyGraph(tuple(reversed(nodes)), tuple(reversed(graph.edges)))
    assert find_cycles(reversed_graph) == groups


def test_overlapping_cycles_are_one_component_with_a_real_directed_witness() -> None:
    edges = (("a", "c"), ("c", "b"), ("b", "a"), ("c", "d"), ("d", "c"))
    graph = DependencyGraph(
        ("a", "b", "c", "d", "isolated"),
        tuple(
            DependencyEdge(a, b, "candidate" if (a, b) == ("c", "d") else "certain")
            for a, b in edges
        ),
    )
    groups = find_cycles(graph)
    assert len(groups) == 1
    assert groups[0].members == ("a", "b", "c", "d")
    assert groups[0].witness == ("a", "c", "b", "a")
    assert groups[0].contains_candidate_edges


def test_deep_chain_and_large_cycle_are_iterative() -> None:
    nodes = tuple(f"node{i:04}" for i in range(3000))
    edges = tuple(DependencyEdge(a, b, "certain") for a, b in zip(nodes, nodes[1:], strict=False))
    assert find_cycles(DependencyGraph(nodes, edges)) == ()
    cycle = find_cycles(
        DependencyGraph(nodes, edges + (DependencyEdge(nodes[-1], nodes[0], "certain"),))
    )
    assert len(cycle) == 1
    assert cycle[0].members == nodes
    assert len(cycle[0].witness) == 3001


def test_empty_graph_has_no_cycles() -> None:
    assert find_cycles(DependencyGraph()) == ()
