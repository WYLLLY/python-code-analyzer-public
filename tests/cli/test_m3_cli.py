import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from python_code_analyzer.cli import app

runner = CliRunner()


def test_json_stdout_is_only_the_document(tmp_path: Path) -> None:
    (tmp_path / "good.py").write_text("pass\n")
    result = runner.invoke(app, ["analyze", str(tmp_path), "--format", "json"])
    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    data = json.loads(result.stdout)
    assert data["summary"]["files_parsed"] == 1
    assert "\x1b" not in result.stdout


def test_partial_json_export_preserves_exit_one_and_stdout_empty(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("def broken(:\n")
    output = tmp_path / "report.json"
    result = runner.invoke(
        app, ["analyze", str(tmp_path), "--format", "json", "--output", str(output)]
    )
    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert "JSON report written." in result.stderr
    data = json.loads(output.read_text())
    assert data["status"] == "partial"
    assert data["summary"]["files_failed"] == 1


def test_output_requires_json_before_analyzing(tmp_path: Path) -> None:
    output = tmp_path / "report.json"
    result = runner.invoke(app, ["analyze", "missing", "--output", str(output)])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "requires --format json" in result.stderr
    assert not output.exists()


@pytest.mark.parametrize("kind", ["directory", "missing_parent", "source", "symlink"])
def test_export_errors_are_fatal_and_do_not_damage_inputs(tmp_path: Path, kind: str) -> None:
    source = tmp_path / "good.py"
    source.write_text("pass\n")
    if kind == "directory":
        output = tmp_path
    elif kind == "missing_parent":
        output = tmp_path / "missing/report.json"
    elif kind == "symlink":
        output = tmp_path / "report.json"
        output.symlink_to(source)
    else:
        output = source
    result = runner.invoke(
        app, ["analyze", str(tmp_path), "--format", "json", "--output", str(output)]
    )
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Error:" in result.stderr
    assert source.read_text() == "pass\n"
    assert not list(tmp_path.glob(".pyanalyzer-*"))


def test_text_cli_includes_metrics_and_limits(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("pass\n")
    result = runner.invoke(app, ["analyze", str(tmp_path), "--format", "text"])
    assert result.exit_code == 0, result.output
    assert "Coupling" in result.stdout and "Structure" in result.stdout
    assert "Resolution limits" in result.stdout


def test_fatal_json_input_does_not_emit_a_fake_report(tmp_path: Path) -> None:
    result = runner.invoke(app, ["analyze", str(tmp_path / "missing"), "--format", "json"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Error:" in result.stderr


def test_real_json_cli_is_identical_across_roots_and_process_hash_seeds(tmp_path: Path) -> None:
    results = []
    for name, seed, order in (("one", "1", ("a.py", "b.py")), ("two", "2", ("b.py", "a.py"))):
        root = tmp_path / name
        root.mkdir()
        sources = {"a.py": "import b\nif flag:\n    pass\n", "b.py": "import a\n"}
        for filename in order:
            (root / filename).write_text(sources[filename])
        result = subprocess.run(
            [
                sys.executable,
                "-P",
                "-m",
                "python_code_analyzer",
                "analyze",
                str(root),
                "--format",
                "json",
            ],
            cwd=tmp_path.parent,
            capture_output=True,
            check=False,
            timeout=20,
            env={**os.environ, "PYTHONHASHSEED": seed, "NO_COLOR": "1"},
        )
        assert result.returncode == 0, result.stderr
        assert result.stderr == b""
        assert json.loads(result.stdout)["summary"]["cyclic_components"] == 1
        results.append(result.stdout)
    assert results[0] == results[1]


def test_synthetic_two_hundred_module_repository(tmp_path: Path) -> None:
    for i in range(200):
        (tmp_path / f"m{i:03}.py").write_text(f"import m{(i + 1) % 200:03}\n")
    result = runner.invoke(app, ["analyze", str(tmp_path), "--format", "json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["summary"]["files_parsed"] == 200
    assert data["summary"]["internal_edges"] == 200
    assert data["summary"]["cyclic_components"] == 1
    assert len(data["cycles"][0]["members"]) == 200
    assert len(data["cycles"][0]["witness"]) == 201
