import ast
from pathlib import Path

import pytest

from python_code_analyzer.discovery import discover_files
from python_code_analyzer.imports import extract_imports, resolve_imports
from python_code_analyzer.indexing import build_module_index
from python_code_analyzer.models import ImportReference, ModuleIndex, ResolutionResult, SourceFile


def project(root: Path, names: tuple[str, ...], roots: tuple[str, ...] = (".",)) -> ModuleIndex:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pass\n")
    return build_module_index(discover_files(root).sources, tuple(root / r for r in roots))


def reference(
    source: str, name: str | None, *, member: str | None = None, level: int = 0
) -> ImportReference:
    return ImportReference(
        source,
        "import" if member is None else "from",
        name if member is not None else None,
        (member,) if member is not None else (name or "",),
        level,
        1,
        0,
    )


def targets(result: ResolutionResult) -> list[tuple[str, str]]:
    return [(t.target_id, t.certainty) for item in result.imports for t in item.targets]


def test_extracts_aliases_nested_and_relative_imports(tmp_path: Path) -> None:
    text = (
        "import os, pkg.mod as alias\n"
        "if TYPE_CHECKING:\n    from .sub import Name as N\n"
        "def function():\n    import nested\n"
        "try:\n    from ..other import *\nexcept ImportError:\n    import fallback\n"
    )
    refs = extract_imports(SourceFile("pkg/file.py", tmp_path / "pkg/file.py"), ast.parse(text))
    assert [(r.kind, r.module, r.names, r.level, r.line, r.column_utf8) for r in refs] == [
        ("import", None, ("os", "pkg.mod"), 0, 1, 0),
        ("from", "sub", ("Name",), 1, 3, 4),
        ("import", None, ("nested",), 0, 5, 4),
        ("from", "other", ("*",), 2, 7, 4),
        ("import", None, ("fallback",), 0, 9, 4),
    ]


def test_dynamic_hints_are_not_evaluated(tmp_path: Path) -> None:
    text = '__import__("pkg.mod"); importlib.import_module(variable)\nload("not_detected")\n'
    refs = extract_imports(SourceFile("main.py", tmp_path / "main.py"), ast.parse(text))
    assert [(r.kind, r.module) for r in refs] == [("dynamic", "pkg.mod"), ("dynamic", None)]


def test_extraction_does_not_add_a_recursion_limit(tmp_path: Path) -> None:
    tree = ast.parse("import target\n")
    node = tree.body[0]
    for _ in range(3000):
        node = ast.If(test=ast.Constant(True), body=[node], orelse=[])
    tree.body = [node]
    refs = extract_imports(SourceFile("deep.py", tmp_path / "deep.py"), tree)
    assert len(refs) == 1 and refs[0].names == ("target",)


@pytest.mark.parametrize(
    "name,classification,expected",
    [
        ("pkg.module", "internal", [("pkg/module.py", "certain")]),
        ("pkg", "namespace", []),
        ("os.not_validated", "stdlib", []),
        ("third_party_missing", "external", []),
        ("pkg.missing", "unresolved", []),
    ],
)
def test_absolute_import_classifications(
    tmp_path: Path, name: str, classification: str, expected: list[tuple[str, str]]
) -> None:
    index = project(tmp_path, ("main.py", "pkg/module.py"))
    result = resolve_imports((reference("main.py", name),), index)
    assert [r.classification for r in result.imports] == [classification]
    assert targets(result) == expected
    if classification in ("external", "unresolved"):
        assert result.diagnostics and result.diagnostics[0].severity == "warning"


def test_from_symbol_retains_base_and_member_module_is_only_candidate(tmp_path: Path) -> None:
    index = project(tmp_path, ("main.py", "pkg/__init__.py", "pkg/child.py", "pkg/service.py"))
    result = resolve_imports(
        (
            reference("main.py", "pkg", member="child"),
            reference("main.py", "pkg.service", member="Symbol"),
        ),
        index,
    )
    assert targets(result) == [
        ("pkg/__init__.py", "certain"),
        ("pkg/child.py", "candidate"),
        ("pkg/service.py", "certain"),
    ]
    assert any(d.code == "from_member_candidate" for d in result.diagnostics)


def test_relative_imports_use_file_and_initializer_package_context(tmp_path: Path) -> None:
    index = project(
        tmp_path,
        (
            "pkg/__init__.py",
            "pkg/a.py",
            "pkg/sub/__init__.py",
            "pkg/sub/b.py",
        ),
    )
    result = resolve_imports(
        (
            reference("pkg/sub/b.py", "a", member="Symbol", level=2),
            reference("pkg/sub/__init__.py", None, member="b", level=1),
            reference("pkg/__init__.py", None, member="a", level=1),
        ),
        index,
    )
    assert targets(result) == [
        # Results follow canonical source/position order, not caller order.
        ("pkg/a.py", "candidate"),
        ("pkg/sub/b.py", "candidate"),
        ("pkg/a.py", "certain"),
    ]
    assert all(t.target_id != r.reference.source_id for r in result.imports for t in r.targets)


@pytest.mark.parametrize("source,level", [("script.py", 1), ("pkg/a.py", 2)])
def test_invalid_relative_import_has_no_absolute_fallback(
    tmp_path: Path, source: str, level: int
) -> None:
    index = project(tmp_path, ("script.py", "pkg/a.py", "other.py"))
    result = resolve_imports((reference(source, "other", member="Symbol", level=level),), index)
    assert [r.classification for r in result.imports] == ["unresolved"]
    assert targets(result) == []
    assert [d.code for d in result.diagnostics] == ["invalid_relative_import"]


@pytest.mark.parametrize(
    "names,roots,requested",
    [
        (("one/pkg/__init__.py", "two/pkg/child.py", "main.py"), ("one", "two"), "pkg.child"),
        (("one/x.py", "two/x.py", "main.py"), ("one", "two"), "x"),
        (("a.py", "a/child.py", "main.py"), (".",), "a.child"),
        (("json.py", "main.py"), (".",), "json"),
    ],
)
def test_ambiguous_prefix_never_produces_a_certain_target(
    tmp_path: Path, names: tuple[str, ...], roots: tuple[str, ...], requested: str
) -> None:
    index = project(tmp_path, names, roots)
    result = resolve_imports((reference("main.py", requested),), index)
    assert [r.classification for r in result.imports] == ["ambiguous"]
    assert targets(result) == []


def test_star_namespace_member_and_dynamic_limits_are_explicit(tmp_path: Path) -> None:
    index = project(tmp_path, ("main.py", "ns/child.py", "module.py"))
    result = resolve_imports(
        (
            reference("main.py", "module", member="*"),
            reference("main.py", "ns", member="missing"),
            ImportReference("main.py", "dynamic", "ns.child", (), 0, 3, 0),
        ),
        index,
    )
    assert [r.classification for r in result.imports] == ["internal", "unresolved", "dynamic"]
    assert targets(result) == [("module.py", "certain")]
    assert {d.code for d in result.diagnostics} == {
        "star_import",
        "unresolved_import",
        "dynamic_import",
    }


def test_namespace_member_candidate_and_duplicate_occurrences_are_retained(tmp_path: Path) -> None:
    index = project(tmp_path, ("main.py", "ns/child.py"))
    ref = reference("main.py", "ns", member="child")
    result = resolve_imports((ref, ref), index)
    assert targets(result) == [("ns/child.py", "candidate"), ("ns/child.py", "candidate")]
    assert len(result.imports) == 2
