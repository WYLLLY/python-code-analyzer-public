from pathlib import Path

from python_code_analyzer.analysis import analyze
from python_code_analyzer.models import AnalysisOptions


def write_repository(root: Path, sources: dict[str, str]) -> None:
    for name, text in sources.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_real_repository_graph_and_relative_cycle(tmp_path: Path) -> None:
    write_repository(
        tmp_path,
        {
            "pkg/__init__.py": "from . import a\n",
            "pkg/a.py": "from .b import B\nimport unknown_external\nA = 1\n",
            "pkg/b.py": "from .a import A\nB = 1\n",
            "isolated.py": "pass\n",
        },
    )
    report = analyze(tmp_path)
    assert report.status == "complete"
    assert report.graph.nodes == ("isolated.py", "pkg/__init__.py", "pkg/a.py", "pkg/b.py")
    assert [(e.source, e.target, e.certainty) for e in report.graph.edges] == [
        ("pkg/__init__.py", "pkg/a.py", "candidate"),
        ("pkg/a.py", "pkg/b.py", "certain"),
        ("pkg/b.py", "pkg/a.py", "certain"),
    ]
    assert len(report.cycles) == 1
    assert report.cycles[0].members == ("pkg/a.py", "pkg/b.py")
    assert report.cycles[0].witness == ("pkg/a.py", "pkg/b.py", "pkg/a.py")
    assert not report.cycles[0].contains_candidate_edges
    assert any(d.code == "external_import" for d in report.diagnostics)


def test_invalid_target_is_indexed_before_parsing(tmp_path: Path) -> None:
    write_repository(tmp_path, {"a.py": "import broken\n", "broken.py": "def broken(:\n"})
    report = analyze(tmp_path)
    assert report.status == "partial"
    assert report.graph.nodes == ("a.py", "broken.py")
    assert [(e.source, e.target) for e in report.graph.edges] == [("a.py", "broken.py")]
    assert report.cycles == ()
    assert not any(d.code == "external_import" for d in report.diagnostics)


def test_src_layout_and_overrides_keep_all_files(tmp_path: Path) -> None:
    write_repository(
        tmp_path, {"src/a.py": "import b\n", "src/b.py": "pass\n", "tools.py": "import a\n"}
    )
    default = analyze(tmp_path)
    explicit = analyze(tmp_path, AnalysisOptions(source_roots=(Path("src"),)))
    assert default.source_roots == (".", "src")
    assert explicit.source_roots == ("src",)
    assert default.graph == explicit.graph
    assert len(explicit.graph.nodes) == 3
    assert [(e.source, e.target) for e in explicit.graph.edges] == [
        ("src/a.py", "src/b.py"),
        ("tools.py", "src/a.py"),
    ]
    assert next(f for f in explicit.files if f.source.id == "tools.py").module_name is None


def test_multiple_roots_and_ambiguities_are_deterministic(tmp_path: Path) -> None:
    write_repository(
        tmp_path,
        {
            "one/acme/__init__.py": "pass\n",
            "two/acme/feature.py": "pass\n",
            "consumer.py": "import acme.feature\n__import__('acme.feature')\n",
        },
    )
    first = analyze(tmp_path, AnalysisOptions(source_roots=(Path("one"), Path("two"))))
    reverse = analyze(tmp_path, AnalysisOptions(source_roots=(Path("two"), Path("one"))))
    assert first == reverse
    assert len(first.graph.nodes) == 3
    assert not first.graph.edges
    assert {r.classification for r in first.imports} == {"ambiguous", "dynamic"}


def test_candidate_cycle_and_self_import_are_visible(tmp_path: Path) -> None:
    write_repository(
        tmp_path,
        {
            "pkg/a.py": "from . import b\n",
            "pkg/b.py": "from . import a\n",
            "self_ref.py": "import self_ref\n",
        },
    )
    report = analyze(tmp_path)
    assert [c.members for c in report.cycles] == [("pkg/a.py", "pkg/b.py"), ("self_ref.py",)]
    assert report.cycles[0].contains_candidate_edges
    assert report.cycles[1].witness == ("self_ref.py", "self_ref.py")


def test_import_resolution_does_not_execute_target_initializers(tmp_path: Path) -> None:
    sentinel = tmp_path / "executed"
    write_repository(
        tmp_path,
        {
            "main.py": "import pkg.module\n",
            "pkg/__init__.py": f"open({str(sentinel)!r}, 'w').close()\nraise RuntimeError()\n",
            "pkg/module.py": "import main\n",
        },
    )
    report = analyze(tmp_path)
    assert report.files_parsed == 3
    assert len(report.cycles) == 1
    assert not sentinel.exists()
