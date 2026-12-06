import json
from pathlib import Path

from typer.testing import CliRunner

from python_code_analyzer.cli import app


def test_documented_demo_runs_without_importing_its_missing_dependency() -> None:
    root = Path(__file__).resolve().parents[2] / "examples/demo_project"
    result = CliRunner().invoke(app, ["analyze", str(root), "--format", "json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    summary = data["summary"]
    assert summary["files_parsed"] == summary["graph_nodes"] == 11
    assert summary["internal_edges"] == 12
    assert summary["cyclic_components"] == 1
    assert summary["high_coupling_modules"] == summary["high_complexity_files"] == 1
    assert data["cycles"][0]["witness"] == ["demo/a.py", "demo/b.py", "demo/a.py"]
    assert {i["classification"] for i in data["imports"]} >= {"dynamic", "external"}
