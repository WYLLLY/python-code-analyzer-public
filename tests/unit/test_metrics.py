import ast
from pathlib import Path

import pytest

from python_code_analyzer.metrics import measure_coupling, measure_structure
from python_code_analyzer.models import DependencyEdge, DependencyGraph, FileAnalysis, SourceFile


@pytest.mark.parametrize(
    "text,decisions,depth",
    [
        ("pass\n", 0, 0),
        ("if a:\n    pass\nelif b:\n    pass\n", 2, 2),
        ("x = a if b else c\n", 1, 0),
        ("while a:\n    for b in items:\n        if b:\n            pass\n", 3, 3),
        ("x = a and b and c or d\n", 3, 0),
        ("x = [i for i in xs if i for j in ys if j]\n", 4, 0),
        ("match x:\n    case 1:\n        pass\n    case _:\n        pass\n", 2, 1),
        ("try:\n    pass\nexcept ValueError:\n    pass\nexcept TypeError:\n    pass\n", 2, 1),
        ("try:\n    pass\nexcept* ValueError:\n    pass\n", 1, 1),
        (
            "async def f():\n    async with context:\n        async for x in xs:\n            if x:\n                pass\n",
            2,
            3,
        ),
        ("if a:\n    def f():\n        if b:\n            pass\n", 2, 1),
        ("if a:\n    class C:\n        if b:\n            pass\n", 2, 1),
    ],
)
def test_structure_rules_are_explicit(text: str, decisions: int, depth: int) -> None:
    tree = ast.parse(text)
    measured = measure_structure(tree)
    assert measured.ast_nodes == sum(1 for _ in ast.walk(tree))
    assert measured.decision_points == decisions
    assert measured.max_nesting_depth == depth
    assert not measured.high_complexity


@pytest.mark.parametrize("decisions,high", [(19, False), (20, True), (21, True)])
def test_decision_threshold(decisions: int, high: bool) -> None:
    text = "if condition:\n    pass\n" * decisions
    metric = measure_structure(ast.parse(text))
    assert metric.decision_points == decisions
    assert metric.high_complexity is high


@pytest.mark.parametrize("depth,high", [(4, False), (5, True), (6, True)])
def test_nesting_threshold(depth: int, high: bool) -> None:
    text = "".join("    " * n + "if condition:\n" for n in range(depth)) + "    " * depth + "pass\n"
    metric = measure_structure(ast.parse(text))
    assert metric.max_nesting_depth == depth
    assert metric.high_complexity is high


def test_lambda_scope_resets_depth_and_structure_walk_is_iterative() -> None:
    tree = ast.parse("if condition:\n    x = lambda: 1\n")
    assert measure_structure(tree).max_nesting_depth == 1
    node = ast.parse("pass").body[0]
    for _ in range(3000):
        node = ast.If(test=ast.Constant(True), body=[node], orelse=[])
    deep = measure_structure(ast.Module(body=[node], type_ignores=[]))
    assert deep.max_nesting_depth == deep.decision_points == 3000


@pytest.mark.parametrize("degree,high", [(9, False), (10, True), (11, True)])
def test_coupling_threshold_and_distinct_neighbors(tmp_path: Path, degree: int, high: bool) -> None:
    names = ("hub.py", *(f"n{i}.py" for i in range(degree)))
    files = tuple(FileAnalysis(SourceFile(n, tmp_path / n), True) for n in names)
    edges = tuple(
        DependencyEdge("hub.py", n, "candidate" if i == 1 else "certain")
        for i, n in enumerate(names[1:])
    )
    graph = DependencyGraph(
        names, edges + edges + (DependencyEdge("hub.py", "hub.py", "candidate"),)
    )
    metrics = measure_coupling(files, graph)
    assert set(metrics) == set(names)
    hub = metrics["hub.py"]
    assert (hub.fan_in, hub.fan_out, hub.coupling) == (0, degree, degree)
    assert hub.candidate_fan_out == 1
    assert hub.candidate_fan_in == 0
    assert hub.high_coupling is high
    assert metrics["n1.py"].candidate_fan_in == 1


def test_failed_parse_has_unknown_outgoing_metrics_but_observed_incoming(tmp_path: Path) -> None:
    files = (
        FileAnalysis(SourceFile("bad.py", tmp_path / "bad.py"), False),
        FileAnalysis(SourceFile("good.py", tmp_path / "good.py"), True),
    )
    graph = DependencyGraph(
        ("bad.py", "good.py"), (DependencyEdge("good.py", "bad.py", "candidate"),)
    )
    metrics = measure_coupling(files, graph)
    bad = metrics["bad.py"]
    assert bad.fan_in == bad.candidate_fan_in == 1
    assert bad.fan_out is bad.coupling is bad.candidate_fan_out is None
    assert not bad.high_coupling


def test_combined_fan_in_out_excludes_self(tmp_path: Path) -> None:
    files = tuple(FileAnalysis(SourceFile(n, tmp_path / n), True) for n in ("a", "b"))
    graph = DependencyGraph(
        ("a", "b"),
        tuple(DependencyEdge(a, b, "certain") for a, b in (("a", "a"), ("a", "b"), ("b", "a"))),
    )
    assert measure_coupling(files, graph)["a"].coupling == 2
