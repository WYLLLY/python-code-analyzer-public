import json
import os
from pathlib import Path
from typing import Any

import pytest

from python_code_analyzer import reporting
from python_code_analyzer.analysis import analyze
from python_code_analyzer.models import AnalysisError


def test_export_writes_utf8_json_and_replaces_existing_report(tmp_path: Path) -> None:
    (tmp_path / "é.py").write_text("pass\n")
    output = tmp_path / "résultat.json"
    output.write_text("old report")
    report = analyze(tmp_path)
    reporting.export_json(report, output)
    assert output.read_bytes() == reporting.to_json(report).encode("utf-8")
    assert json.loads(output.read_text())["modules"][0]["id"] == "é.py"
    assert not list(tmp_path.glob(".pyanalyzer-*"))


def test_export_never_replaces_source_even_when_parsing_failed(tmp_path: Path) -> None:
    source = tmp_path / "invalid.py"
    source.write_text("def broken(:\n")
    before = source.read_bytes()
    with pytest.raises(AnalysisError, match="source"):
        reporting.export_json(analyze(tmp_path), source)
    assert source.read_bytes() == before
    assert not list(tmp_path.glob(".pyanalyzer-*"))


def test_export_refuses_same_file_identity_through_an_alias(tmp_path: Path) -> None:
    source = tmp_path / "safe.py"
    source.write_text("SENTINEL = 123\n")
    report = analyze(tmp_path)
    alias = tmp_path / "SAFE.py"
    # Case alias on insensitive filesystems; hard-link alias elsewhere.
    if not alias.exists():
        alias.hardlink_to(source)
    assert alias.samefile(source)
    before = source.read_bytes()
    with pytest.raises(AnalysisError, match="source"):
        reporting.export_json(report, alias)
    assert source.read_bytes() == alias.read_bytes() == before
    assert not list(tmp_path.glob(".pyanalyzer-*"))


@pytest.mark.parametrize("broken", [False, True])
def test_export_refuses_symbolic_destination(tmp_path: Path, broken: bool) -> None:
    target = tmp_path / "target.json"
    if not broken:
        target.write_text("preserve")
    output = tmp_path / "link.json"
    output.symlink_to(target)
    with pytest.raises(AnalysisError, match="symbolic"):
        reporting.export_json(analyze(tmp_path), output)
    assert output.is_symlink()
    if not broken:
        assert target.read_text() == "preserve"


def test_failed_replace_preserves_destination_and_cleans_temporary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "source.py").write_text("pass\n")
    output = tmp_path / "report.json"
    output.write_text("preserve")
    report = analyze(tmp_path)

    def denied(*args: Any, **kwargs: Any) -> Any:
        raise PermissionError("private absolute path")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", denied)
        with pytest.raises(AnalysisError, match="could not be written"):
            reporting.export_json(report, output)
    assert output.read_text() == "preserve"
    assert not list(tmp_path.glob(".pyanalyzer-*"))


def test_serialization_finishes_before_destination_is_touched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "report.json"
    output.write_text("preserve")

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise ValueError("serialization failed")

    monkeypatch.setattr(reporting, "to_json", fail)
    with pytest.raises(ValueError, match="serialization failed"):
        reporting.export_json(analyze(tmp_path), output)
    assert output.read_text() == "preserve"
    assert not list(tmp_path.glob(".pyanalyzer-*"))


def test_export_still_works_when_a_source_has_disappeared(tmp_path: Path) -> None:
    source = tmp_path / "gone.py"
    source.write_text("pass\n")
    report = analyze(tmp_path)
    source.unlink()
    output = tmp_path / "existing.json"
    output.write_text("old")
    reporting.export_json(report, output)
    assert json.loads(output.read_text())["modules"][0]["id"] == "gone.py"


@pytest.mark.parametrize("missing", [False, True])
def test_export_unavailable_destination_is_a_controlled_error(
    tmp_path: Path, missing: bool
) -> None:
    output = tmp_path / "missing/report.json" if missing else tmp_path
    with pytest.raises(AnalysisError, match="could not be written"):
        reporting.export_json(analyze(tmp_path), output)
    assert not list(tmp_path.glob(".pyanalyzer-*"))
