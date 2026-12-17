import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from python_code_analyzer import __version__
from python_code_analyzer.cli import app

runner = CliRunner()


def test_help_and_version() -> None:
    assert runner.invoke(app, ["--help"]).exit_code == 0
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert f"Python Code Analyzer {__version__}" in result.stdout


def test_cli_counts_and_relative_paths(tmp_path: Path) -> None:
    (tmp_path / "[bold]good.py").write_text("pass\n")
    (tmp_path / "bad.py").write_text("def broken(:\n")
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 1
    assert "Status: partial" in result.stdout
    assert "Files discovered: 2" in result.stdout
    assert "Files parsed: 1" in result.stdout
    assert "Files failed: 1" in result.stdout
    assert "[bold]good.py" in result.stdout
    assert "syntax_error" in result.stdout
    assert str(tmp_path) not in result.stdout
    assert result.stderr == ""


def test_default_root_and_repeatable_excludes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("first.py", "second.py", "good.py"):
        (tmp_path / name).write_text("pass\n")
    result = runner.invoke(app, ["analyze", "--exclude", "first.py", "--exclude", "second.py"])
    assert result.exit_code == 0
    assert "Files discovered: 1" in result.stdout
    assert "PARSED good.py" in result.stdout


def test_empty_cli_is_success_with_warning(tmp_path: Path) -> None:
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 0
    assert "Status: complete" in result.stdout
    assert "Files discovered: 0" in result.stdout
    assert "no_python_files" in result.stdout


@pytest.mark.parametrize("is_file", [False, True])
def test_fatal_root_uses_stderr(tmp_path: Path, is_file: bool) -> None:
    path = tmp_path / "invalid"
    if is_file:
        path.write_text("pass")
    result = runner.invoke(app, ["analyze", str(path)])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Error:" in result.stderr
    assert str(tmp_path) not in result.stderr


def test_inaccessible_subdirectory_has_exit_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "blocked").mkdir()
    (tmp_path / "ok.py").write_text("pass\n")
    original = os.scandir

    def denied(path: Any) -> Any:
        if Path(path).name == "blocked":
            raise PermissionError
        return original(path)

    monkeypatch.setattr(os, "scandir", denied)
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 1
    assert "Discovery errors: 1" in result.stdout
    assert "Files discovered: 1" in result.stdout


def test_installed_module_and_console_entrypoint(tmp_path: Path) -> None:
    (tmp_path / "valid.py").write_text('template = t"hello {name}"\n')
    for command in (
        [sys.executable, "-I", "-m", "python_code_analyzer"],
        [str(Path(sys.executable).parent / "pyanalyzer")],
    ):
        result = subprocess.run(
            [*command, "analyze", str(tmp_path)],
            cwd=tmp_path.parent,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
            env={**os.environ, "NO_COLOR": "1"},
        )
        assert result.returncode == 0, result.stderr
        assert "Files parsed: 1" in result.stdout
        assert result.stderr == ""


def test_memory_exhaustion_is_fatal_without_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def exhausted(*args: Any, **kwargs: Any) -> Any:
        raise MemoryError

    monkeypatch.setattr("python_code_analyzer.cli.analyze", exhausted)
    result = runner.invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Error: Analysis ran out of memory." in result.stderr
    assert "Traceback" not in result.stderr


def test_text_output_is_reproducible_across_roots_and_hash_seeds(tmp_path: Path) -> None:
    outputs = []
    for name, seed in (("one", "1"), ("two", "2")):
        root = tmp_path / name
        root.mkdir()
        for file in ("z.py", "a.py"):
            (root / file).write_text("pass\n")
        result = subprocess.run(
            [sys.executable, "-P", "-m", "python_code_analyzer", "analyze", str(root)],
            cwd=tmp_path.parent,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
            env={**os.environ, "NO_COLOR": "1", "COLUMNS": "100", "PYTHONHASHSEED": seed},
        )
        assert result.returncode == 0, result.stderr
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize(
    ("option", "code"),
    [("--max-files", "file_budget_exceeded"), ("--max-references", "reference_budget_exceeded")],
)
def test_budget_produces_a_partial_report(tmp_path: Path, option: str, code: str) -> None:
    (tmp_path / "a.py").write_text("import b\nimport os\n")
    (tmp_path / "b.py").write_text("pass\n")
    result = runner.invoke(app, ["analyze", str(tmp_path), "--format", "json", option, "1"])
    assert result.exit_code == 1
    report = json.loads(result.stdout)
    assert report["status"] == "partial"
    assert code in {item["code"] for item in report["diagnostics"]}
