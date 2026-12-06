import os
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from python_code_analyzer.cli import app

runner = CliRunner()


def make_cycle(root: Path) -> None:
    (root / "src").mkdir(parents=True)
    (root / "src/a.py").write_text("import b\n")
    (root / "src/b.py").write_text("import a\n")


def test_cli_shows_graph_and_static_cycles(tmp_path: Path) -> None:
    make_cycle(tmp_path)
    result = runner.invoke(app, ["analyze", str(tmp_path), "--source-root", "src"])
    assert result.exit_code == 0, result.output
    assert "Graph nodes: 2" in result.stdout
    assert "Internal edges: 2" in result.stdout
    assert "Cyclic components: 1" in result.stdout
    assert "src/a.py -> src/b.py -> src/a.py" in result.stdout
    assert "Static" in result.stdout
    assert str(tmp_path) not in result.stdout


def test_cli_rejects_invalid_source_root(tmp_path: Path) -> None:
    result = runner.invoke(app, ["analyze", str(tmp_path), "--source-root", "missing"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Error:" in result.stderr


def test_cli_source_root_order_and_process_hash_seed_do_not_change_output(tmp_path: Path) -> None:
    outputs = []
    for name, seed, roots in (("one", "1", ("src", ".")), ("two", "2", (".", "src"))):
        root = tmp_path / name
        make_cycle(root)
        result = subprocess.run(
            [
                sys.executable,
                "-P",
                "-m",
                "python_code_analyzer",
                "analyze",
                str(root),
                "--source-root",
                roots[0],
                "--source-root",
                roots[1],
            ],
            cwd=tmp_path.parent,
            env={**os.environ, "PYTHONHASHSEED": seed, "NO_COLOR": "1", "COLUMNS": "100"},
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        assert result.returncode == 0, result.stderr
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1]
