"""Directed static-reference graph and iterative strongly connected components."""

from collections import defaultdict
from collections.abc import Iterator

from python_code_analyzer.models import (
    CycleGroup,
    DependencyEdge,
    DependencyGraph,
    EdgeProvenance,
    ResolutionResult,
    SourceFile,
)


def build_graph(sources: tuple[SourceFile, ...], resolutions: ResolutionResult) -> DependencyGraph:
    nodes = tuple(sorted({source.id for source in sources}))
    node_set = set(nodes)
    occurrences: dict[tuple[str, str], list[EdgeProvenance]] = defaultdict(list)
    for item in resolutions.imports:
        for imported in item.targets:
            source = item.reference.source_id
            if source not in node_set or imported.target_id not in node_set:
                raise ValueError("Internal import target/source is not a graph node.")
            occurrences[source, imported.target_id].append(
                EdgeProvenance(item.reference, imported.certainty)
            )
    edges = []
    for (source, target), provenances in sorted(occurrences.items()):
        ordered = tuple(
            sorted(
                provenances,
                key=lambda p: (
                    p.reference.line,
                    p.reference.column_utf8,
                    p.reference.kind,
                    p.reference.module or "",
                    p.reference.names,
                    p.reference.level,
                    p.certainty,
                ),
            )
        )
        edges.append(
            DependencyEdge(
                source,
                target,
                "certain" if any(p.certainty == "certain" for p in ordered) else "candidate",
                ordered,
            )
        )
    return DependencyGraph(nodes, tuple(edges))


def _components(adjacency: dict[str, tuple[str, ...]]) -> list[tuple[str, ...]]:
    """Tarjan, with explicit DFS frames and the separate SCC stack."""
    indices: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    active: set[str] = set()
    components: list[tuple[str, ...]] = []

    def enter(node: str) -> None:
        indices[node] = len(indices)
        low[node] = indices[node]
        stack.append(node)
        active.add(node)

    for start in adjacency:
        if start in indices:
            continue
        enter(start)
        frames: list[tuple[str, Iterator[str]]] = [(start, iter(adjacency[start]))]
        while frames:
            node, neighbors = frames[-1]
            target = next(neighbors, None)
            if target is None:
                frames.pop()
                if frames:
                    parent = frames[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == indices[node]:
                    members = []
                    while True:
                        member = stack.pop()
                        active.remove(member)
                        members.append(member)
                        if member == node:
                            break
                    components.append(tuple(sorted(members)))
            elif target not in indices:
                enter(target)
                frames.append((target, iter(adjacency[target])))
            elif target in active:
                low[node] = min(low[node], indices[target])
    return components


def _witness(members: tuple[str, ...], adjacency: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    allowed = set(members)
    path = [members[0]]
    offsets = {members[0]: 0}
    finished: set[str] = set()

    def neighbors(node: str) -> Iterator[str]:
        return (target for target in adjacency[node] if target in allowed)

    frames = [(members[0], neighbors(members[0]))]
    while frames:
        node, iterator = frames[-1]
        target = next(iterator, None)
        if target is None:
            frames.pop()
            offsets.pop(node)
            path.pop()
            finished.add(node)
        elif target in offsets:
            ring = path[offsets[target] :]
            pivot = ring.index(min(ring))
            rotated = ring[pivot:] + ring[:pivot]
            return tuple(rotated + [rotated[0]])
        elif target not in finished:
            offsets[target] = len(path)
            path.append(target)
            frames.append((target, neighbors(target)))
    raise ValueError("Cyclic component has no directed witness.")


def find_cycles(graph: DependencyGraph) -> tuple[CycleGroup, ...]:
    neighbors: dict[str, set[str]] = {node: set() for node in sorted(graph.nodes)}
    candidates: dict[str, set[str]] = defaultdict(set)
    for edge in graph.edges:
        neighbors[edge.source].add(edge.target)
        if edge.certainty == "candidate":
            candidates[edge.source].add(edge.target)
    adjacency = {node: tuple(sorted(targets)) for node, targets in neighbors.items()}
    cycles = []
    for members in _components(adjacency):
        if len(members) == 1 and members[0] not in neighbors[members[0]]:
            continue
        allowed = set(members)
        cycles.append(
            CycleGroup(
                members,
                _witness(members, adjacency),
                any(target in allowed for source in members for target in candidates[source]),
            )
        )
    return tuple(sorted(cycles, key=lambda c: c.members))
