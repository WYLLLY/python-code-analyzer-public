import json
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from python_code_analyzer.analysis import analyze
from python_code_analyzer.models import AnalysisOptions
from python_code_analyzer.reporting import render_text, to_json


def test_json_schema_complete_and_machine_readable(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("import b\n")
    (tmp_path / "b.py").write_text("import a\n")
    text = to_json(analyze(tmp_path))
    data = json.loads(text)
    assert set(data) == {
        "schema_version",
        "tool",
        "status",
        "config",
        "summary",
        "modules",
        "imports",
        "edges",
        "cycles",
        "diagnostics",
    }
    assert data["schema_version"] == "1.0"
    assert data["status"] == "complete"
    assert data["summary"]["files_parsed"] == 2
    assert data["summary"]["internal_edges"] == 2
    assert data["summary"]["cyclic_components"] == 1
    assert data["summary"]["diagnostic_counts"] == {"error": 0, "warning": 0, "info": 0}
    assert data["modules"][0]["metrics"]["structure"]["decision_points"] == 0
    assert data["modules"][0]["metrics"]["coupling"]["coupling"] == 2
    assert data["imports"][0]["reference"]["source_id"] == "a.py"
    assert data["edges"][0]["provenances"][0]["certainty"] == "certain"
    assert data["cycles"][0]["witness"] == ["a.py", "b.py", "a.py"]
    assert text.endswith("\n") and not text.endswith("\n\n")
    assert str(tmp_path) not in text
    assert "\x1b" not in text


def test_json_partial_and_empty_reports(tmp_path: Path) -> None:
    empty = json.loads(to_json(analyze(tmp_path)))
    assert empty["modules"] == empty["edges"] == empty["cycles"] == []
    assert empty["summary"]["diagnostic_counts"]["warning"] == 1
    (tmp_path / "bad.py").write_text("def broken(:\n")
    partial = json.loads(to_json(analyze(tmp_path)))
    assert partial["status"] == "partial"
    assert partial["summary"]["files_failed"] == 1
    assert partial["modules"][0]["parse_status"] == "failed"
    assert partial["modules"][0]["metrics"]["structure"] is None
    assert partial["modules"][0]["metrics"]["coupling"]["fan_out"] is None
    assert partial["modules"][0]["metrics"]["coupling"]["coupling"] is None


def test_json_config_and_thresholds_are_explicit_and_normalized(tmp_path: Path) -> None:
    (tmp_path / "keep.py").write_text("pass\n")
    report = analyze(tmp_path, AnalysisOptions(excludes=("z/*", "a/*", "a/*")))
    config = json.loads(to_json(report))["config"]
    assert config == {
        "source_roots": ["."],
        "excludes": ["a/*", "z/*"],
        "thresholds": {"coupling": 10, "decision_points": 20, "max_nesting_depth": 5},
    }


def test_json_is_identical_after_moving_same_content(tmp_path: Path) -> None:
    outputs = []
    for name, order in (("one", ("é.py", "a.py")), ("two", ("a.py", "é.py"))):
        root = tmp_path / name
        root.mkdir()
        for file in order:
            (root / file).write_text("import missing_dependency\n")
        outputs.append(to_json(analyze(root)))
    assert outputs[0] == outputs[1]
    assert "é.py" in outputs[0]
    assert "\\u00e9" not in outputs[0]


def test_json_handles_unpaired_surrogate_in_dynamic_literal(tmp_path: Path) -> None:
    (tmp_path / "dynamic.py").write_text('__import__("\\ud800")\n')
    encoded = to_json(analyze(tmp_path)).encode("utf-8")
    data = json.loads(encoded)
    assert data["imports"][0]["requested"] == chr(0xD800)


def test_text_retains_inventory_cycles_diagnostics_and_metric_rankings(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("import b\nimport missing\n")
    (tmp_path / "b.py").write_text("import a\n")
    stream = StringIO()
    render_text(analyze(tmp_path), Console(file=stream, width=100, color_system=None))
    text = stream.getvalue()
    assert "Files parsed: 2" in text
    assert "PARSED a.py" in text
    assert "a.py -> b.py -> a.py" in text
    assert "external_import" in text
    assert "Coupling" in text and "Structure" in text
    assert "Resolution limits" in text
    assert str(tmp_path) not in text
    assert "\x1b" not in text


def test_text_rankings_are_limited_to_ten_without_hiding_errors(tmp_path: Path) -> None:
    for i in range(12):
        (tmp_path / f"m{i:02}.py").write_text("pass\n")
    (tmp_path / "bad.py").write_text("def broken(:\n")
    stream = StringIO()
    render_text(analyze(tmp_path), Console(file=stream, width=100, color_system=None))
    text = stream.getvalue()
    # Inventory still lists all files; rankings are distinct sections.
    assert "PARSED m11.py" in text
    assert "syntax_error" in text
    assert "Top 10" in text
    coupling = text.split("Coupling", 1)[1].split("Structure", 1)[0]
    assert "m09.py" in coupling and "m10.py" not in coupling


@pytest.mark.parametrize("count", [19, 20])
def test_summary_counts_high_complexity(tmp_path: Path, count: int) -> None:
    (tmp_path / "structure.py").write_text("if flag:\n    pass\n" * count)
    data = json.loads(to_json(analyze(tmp_path)))
    assert data["summary"]["high_complexity_files"] == int(count >= 20)
