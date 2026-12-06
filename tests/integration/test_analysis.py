import os
from pathlib import Path
from typing import Any

import pytest

from python_code_analyzer.analysis import analyze
from python_code_analyzer.models import AnalysisOptions, ParseResult, SourceFile
from python_code_analyzer.parsing import parse_file


def test_partial_repository_preserves_good_files_and_exact_counts(tmp_path: Path) -> None:
    (tmp_path / "z_good.py").write_text("pass\n")
    (tmp_path / "a_bad.py").write_text("def broken(:\n")
    (tmp_path / "b_encoding.py").write_bytes(b"\xff\n")
    report = analyze(tmp_path)
    assert report.status == "partial"
    assert (report.files_discovered, report.files_parsed, report.files_failed) == (3, 1, 2)
    assert report.discovery_errors == 0
    assert [(f.source.id, f.parsed) for f in report.files] == [
        ("a_bad.py", False),
        ("b_encoding.py", False),
        ("z_good.py", True),
    ]
    assert [(d.path, d.code) for d in report.diagnostics] == [
        ("a_bad.py", "syntax_error"),
        ("b_encoding.py", "encoding_error"),
    ]


def test_empty_repository_is_complete_with_warning(tmp_path: Path) -> None:
    report = analyze(tmp_path)
    assert report.status == "complete"
    assert report.files_discovered == report.files_parsed == report.files_failed == 0
    assert [(d.code, d.severity) for d in report.diagnostics] == [("no_python_files", "warning")]


def test_analysis_applies_exclusions(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("invalid !!!")
    (tmp_path / "good.py").write_text("pass\n")
    report = analyze(tmp_path, AnalysisOptions(excludes=("bad.py",)))
    assert report.status == "complete"
    assert report.files_discovered == report.files_parsed == 1
    assert report.diagnostics == ()


def test_discovery_failure_is_partial_without_inventing_missing_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "blocked").mkdir()
    (tmp_path / "blocked/hidden.py").write_text("pass\n")
    (tmp_path / "good.py").write_text("pass\n")
    original = os.scandir

    def denied(path: Any) -> Any:
        if Path(path).name == "blocked":
            raise PermissionError
        return original(path)

    monkeypatch.setattr(os, "scandir", denied)
    report = analyze(tmp_path)
    assert report.status == "partial"
    assert (report.files_discovered, report.files_parsed, report.files_failed) == (1, 1, 0)
    assert report.discovery_errors == 1
    assert [(d.path, d.code) for d in report.diagnostics] == [("blocked", "discovery_error")]


def test_repository_is_never_imported_and_ast_is_not_retained(tmp_path: Path) -> None:
    sentinel = tmp_path / "executed"
    (tmp_path / "__init__.py").write_text(
        f"from pathlib import Path\nPath({str(sentinel)!r}).touch()\n"
        "raise RuntimeError('target must not run')\n"
    )
    (tmp_path / "child.py").write_text("from .missing import name\n")
    report = analyze(tmp_path)
    assert report.status == "complete"
    assert report.files_parsed == 2
    assert not sentinel.exists()
    assert all(not hasattr(file, "tree") for file in report.files)


def test_file_disappears_between_discovery_and_parsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "gone.py").write_text("pass\n")
    (tmp_path / "kept.py").write_text("pass\n")

    def disappear(source: SourceFile) -> ParseResult:
        if source.id == "gone.py":
            source.path.unlink()
        return parse_file(source)

    monkeypatch.setattr("python_code_analyzer.analysis.parse_file", disappear)
    report = analyze(tmp_path)
    assert report.status == "partial"
    assert (report.files_discovered, report.files_parsed, report.files_failed) == (2, 1, 1)
    assert [(d.path, d.code) for d in report.diagnostics] == [("gone.py", "read_error")]


def test_inaccessible_only_subdirectory_does_not_claim_repository_is_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "blocked").mkdir()
    original = os.scandir

    def denied(path: Any) -> Any:
        if Path(path).name == "blocked":
            raise PermissionError
        return original(path)

    monkeypatch.setattr(os, "scandir", denied)
    report = analyze(tmp_path)
    assert report.status == "partial"
    assert report.files_discovered == report.files_failed == 0
    assert report.discovery_errors == 1
    assert [d.code for d in report.diagnostics] == ["discovery_error"]
