from pathlib import Path
from typing import Any

import pytest

from python_code_analyzer.discovery import discover_files
from python_code_analyzer.models import AnalysisError


def write(root: Path, name: str, content: str = "pass\n") -> Path:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def test_nested_sources_are_sorted_and_relative(tmp_path: Path) -> None:
    for name in ("z.py", "paquet é/__init__.py", "a.py", "paquet é/deep/module.py"):
        write(tmp_path, name)
    write(tmp_path, "other.PY")
    write(tmp_path, "notes.txt")
    result = discover_files(tmp_path)
    assert [s.id for s in result.sources] == [
        "a.py",
        "paquet é/__init__.py",
        "paquet é/deep/module.py",
        "z.py",
    ]
    assert all(s.path == tmp_path / s.id for s in result.sources)
    assert result.root == tmp_path.resolve()
    assert result.diagnostics == ()


@pytest.mark.parametrize(
    "name",
    [
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "__pycache__",
        ".tox",
        ".nox",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "build",
        "dist",
        "node_modules",
        "package.egg-info",
    ],
)
def test_default_exclusions_at_any_depth(tmp_path: Path, name: str) -> None:
    write(tmp_path, f"nested/{name}/hidden.py")
    write(tmp_path, "tests/test_kept.py")
    write(tmp_path, "script.py")
    assert [s.id for s in discover_files(tmp_path).sources] == ["script.py", "tests/test_kept.py"]


@pytest.mark.parametrize("patterns", [("tests/*", "drop.py"), ("tests/", "drop.py")])
def test_custom_exclusions(tmp_path: Path, patterns: tuple[str, ...]) -> None:
    write(tmp_path, "tests/deep/test_drop.py")
    write(tmp_path, "drop.py")
    write(tmp_path, "keep.py")
    assert [s.id for s in discover_files(tmp_path, patterns).sources] == ["keep.py"]


def test_gitignore_does_not_hide_sources(tmp_path: Path) -> None:
    write(tmp_path, ".gitignore", "keep.py\n")
    write(tmp_path, "keep.py")
    assert [s.id for s in discover_files(tmp_path).sources] == ["keep.py"]


def test_empty_repository(tmp_path: Path) -> None:
    assert discover_files(tmp_path).sources == ()


def test_links_are_reported_and_not_followed(tmp_path: Path) -> None:
    write(tmp_path, "real/module.py")
    (tmp_path / "file.py").symlink_to(tmp_path / "real/module.py")
    (tmp_path / "alias").symlink_to(tmp_path / "real", target_is_directory=True)
    (tmp_path / "real/loop").symlink_to(tmp_path, target_is_directory=True)
    (tmp_path / "broken.py").symlink_to(tmp_path / "missing")
    result = discover_files(tmp_path)
    assert [s.id for s in result.sources] == ["real/module.py"]
    assert {(d.path, d.code, d.severity) for d in result.diagnostics} == {
        (p, "symlink_skipped", "info") for p in ("file.py", "alias", "real/loop", "broken.py")
    }


@pytest.mark.parametrize("is_file", [False, True])
def test_invalid_root_is_fatal(tmp_path: Path, is_file: bool) -> None:
    root = write(tmp_path, "file.py") if is_file else tmp_path / "missing"
    with pytest.raises(AnalysisError):
        discover_files(root)


def test_inaccessible_subdirectory_preserves_sibling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    write(tmp_path, "blocked/unknown.py")
    write(tmp_path, "open/known.py")
    original = os.scandir

    def denied(path: Any) -> Any:
        if Path(path).name == "blocked":
            raise PermissionError("sensitive absolute path should not be reported")
        return original(path)

    monkeypatch.setattr(os, "scandir", denied)
    result = discover_files(tmp_path)
    assert [s.id for s in result.sources] == ["open/known.py"]
    assert [(d.path, d.code, d.severity) for d in result.diagnostics] == [
        ("blocked", "discovery_error", "error")
    ]
    assert "sensitive" not in result.diagnostics[0].message


def test_inaccessible_root_is_fatal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    def denied(*args: Any, **kwargs: Any) -> Any:
        raise PermissionError("denied")

    monkeypatch.setattr(os, "scandir", denied)
    with pytest.raises(AnalysisError):
        discover_files(tmp_path)


def test_creation_order_does_not_change_results(tmp_path: Path) -> None:
    for repository, names in (("one", ("z.py", "a.py")), ("two", ("a.py", "z.py"))):
        for name in names:
            write(tmp_path / repository, name)
    assert (
        [s.id for s in discover_files(tmp_path / "one").sources]
        == [s.id for s in discover_files(tmp_path / "two").sources]
        == ["a.py", "z.py"]
    )


def test_symbolic_root_is_not_followed(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    write(target, "module.py")
    link = tmp_path / "link"
    link.symlink_to(target, target_is_directory=True)
    with pytest.raises(AnalysisError, match="symbolic link"):
        discover_files(link)
