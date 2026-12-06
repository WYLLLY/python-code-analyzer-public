from pathlib import Path

import pytest

from python_code_analyzer.discovery import discover_files
from python_code_analyzer.indexing import build_module_index, source_roots_for
from python_code_analyzer.models import AnalysisError, ModuleIndex


def index_project(
    root: Path, names: tuple[str, ...], roots: tuple[str, ...] = (".",)
) -> ModuleIndex:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pass\n", encoding="utf-8")
    return build_module_index(discover_files(root).sources, tuple(root / r for r in roots))


def test_flat_src_packages_and_most_specific_root(tmp_path: Path) -> None:
    index = index_project(
        tmp_path,
        (
            "script.py",
            "src/shop/__init__.py",
            "src/shop/service.py",
            "src/shop/api/__init__.py",
            "src/shop/api/handler.py",
        ),
        (".", "src"),
    )
    assert [(m.source.id, m.name, m.package, m.is_package) for m in index.modules] == [
        ("script.py", "script", "", False),
        ("src/shop/__init__.py", "shop", "shop", True),
        ("src/shop/api/__init__.py", "shop.api", "shop.api", True),
        ("src/shop/api/handler.py", "shop.api.handler", "shop.api", False),
        ("src/shop/service.py", "shop.service", "shop", False),
    ]
    assert "src.shop" not in index.by_name
    assert index.diagnostics == ()


def test_namespace_portions_merge_without_fictitious_modules(tmp_path: Path) -> None:
    index = index_project(tmp_path, ("one/acme/a.py", "two/acme/b.py"), ("one", "two"))
    assert index.namespaces == frozenset({"acme"})
    assert set(index.by_name) == {"acme.a", "acme.b"}
    assert not index.ambiguous


@pytest.mark.parametrize(
    "names,prefix",
    [
        (("one/acme/__init__.py", "two/acme/feature.py"), "acme"),
        (("one/pkg.py", "two/pkg/child.py"), "pkg"),
        (("one/x.py", "two/x.py"), "x"),
        (("pkg/item.py", "pkg/item/__init__.py"), "pkg.item"),
        (("one/pkg/__init__.py", "two/pkg/__init__.py"), "pkg"),
    ],
)
def test_prefix_collisions_are_not_arbitrarily_resolved(
    tmp_path: Path, names: tuple[str, ...], prefix: str
) -> None:
    roots = ("one", "two") if names[0].startswith("one/") else (".",)
    index = index_project(tmp_path, names, roots)
    assert prefix in index.ambiguous
    assert any(d.severity == "warning" for d in index.diagnostics)
    assert len(index.modules) == len(names)


def test_standard_library_shadowing_is_explicit(tmp_path: Path) -> None:
    index = index_project(tmp_path, ("json.py", "normal.py"))
    assert "json" in index.ambiguous
    assert [d.code for d in index.diagnostics] == ["stdlib_shadowing"]


def test_unnameable_and_out_of_roots_files_are_retained(tmp_path: Path) -> None:
    index = index_project(tmp_path, ("src/__init__.py", "src/bad-name.py", "other.py"), ("src",))
    assert len(index.modules) == 3
    assert all(m.name is None and m.package is None for m in index.modules)
    assert {d.path for d in index.diagnostics} == {"src/__init__.py", "src/bad-name.py", "other.py"}


def test_source_root_defaults_overrides_and_order(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    assert source_roots_for(tmp_path) == (tmp_path, tmp_path / "src")
    assert source_roots_for(tmp_path, (Path("src"),)) == (tmp_path / "src",)
    assert source_roots_for(tmp_path, (Path("src"), Path("."), Path("src"))) == (
        tmp_path,
        tmp_path / "src",
    )


@pytest.mark.parametrize("kind", ["missing", "outside", "file", "symlink", "ancestor_symlink"])
def test_invalid_source_roots_are_fatal(tmp_path: Path, kind: str) -> None:
    requested = Path("missing")
    if kind == "outside":
        requested = Path("..")
    elif kind == "file":
        (tmp_path / "file").write_text("pass")
        requested = Path("file")
    elif kind in ("symlink", "ancestor_symlink"):
        (tmp_path / "real/sub").mkdir(parents=True)
        (tmp_path / "link").symlink_to(tmp_path / "real", target_is_directory=True)
        requested = Path("link/sub" if kind == "ancestor_symlink" else "link")
    with pytest.raises(AnalysisError):
        source_roots_for(tmp_path, (requested,))


def test_index_is_independent_of_source_root_and_source_order(tmp_path: Path) -> None:
    for name in ("one/ns/a.py", "two/ns/b.py"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("pass\n")
    sources = discover_files(tmp_path).sources
    roots = (tmp_path / "one", tmp_path / "two")
    forward = build_module_index(sources, roots)
    reverse = build_module_index(tuple(reversed(sources)), tuple(reversed(roots)))
    assert len(forward.modules) == 2
    assert forward == reverse
