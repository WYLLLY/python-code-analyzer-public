from pathlib import Path

from python_code_analyzer.analysis import analyze


def test_metrics_are_attached_without_retaining_ast(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("import broken\nif condition:\n    pass\n")
    (tmp_path / "broken.py").write_text("def broken(:\n")
    report = analyze(tmp_path)
    a, bad = report.files
    assert a.structure is not None and a.structure.decision_points == 1
    assert a.coupling is not None and a.coupling.coupling == 1
    assert a.coupling.fan_out == 1
    assert bad.structure is None
    assert bad.coupling is not None and bad.coupling.fan_in == 1
    assert bad.coupling.fan_out is bad.coupling.coupling is None
    assert all(not hasattr(f, "tree") for f in report.files)


def test_hub_and_structural_complexity_are_reported(tmp_path: Path) -> None:
    for i in range(10):
        (tmp_path / f"leaf{i}.py").write_text("pass\n")
    (tmp_path / "hub.py").write_text(
        "".join(f"import leaf{i}\n" for i in range(10)) + "if condition:\n    pass\n" * 20
    )
    hub = next(f for f in analyze(tmp_path).files if f.source.id == "hub.py")
    assert hub.coupling is not None and hub.coupling.high_coupling
    assert hub.structure is not None and hub.structure.high_complexity
