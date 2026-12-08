import ast
import os
from pathlib import Path
from typing import Any

import pytest

from python_code_analyzer.models import SourceFile
from python_code_analyzer.parsing import parse_file


def source_file(tmp_path: Path, content: bytes) -> SourceFile:
    path = tmp_path / "source.py"
    path.write_bytes(content)
    return SourceFile("source.py", path)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"pass\n",
        'name = "é"\n'.encode(),
        b"\xef\xbb\xbfvalue = 1\n",
        b'# coding: latin-1\nname = "\xe9"\n',
        b"type Alias = list[int]\n",
        b'template = t"hello {name}"\n',
        b"def f(x): # type: (int) -> int\n    return x\n",
        b"return 1\n",
    ],
)
def test_builds_ast_for_python_sources(tmp_path: Path, content: bytes) -> None:
    source = source_file(tmp_path, content)
    result = parse_file(source)
    assert isinstance(result.tree, ast.Module)
    assert result.source == source
    assert result.diagnostics == ()
    if b"# type:" in content:
        function = result.tree.body[0]
        assert isinstance(function, ast.FunctionDef)
        assert function.type_comment == "(int) -> int"


@pytest.mark.parametrize(
    "content, code",
    [
        (b"def broken(:\n", "syntax_error"),
        (b"  pass\n", "syntax_error"),
        (b"value = \x00\n", "syntax_error"),
        (b"# coding: not-a-codec\npass\n", "encoding_error"),
        (b'name = "\xff"\n', "encoding_error"),
        (b"\xef\xbb\xbf# coding: latin-1\npass\n", "encoding_error"),
    ],
)
def test_reports_invalid_sources(tmp_path: Path, content: bytes, code: str) -> None:
    result = parse_file(source_file(tmp_path, content))
    assert result.tree is None
    assert [d.code for d in result.diagnostics] == [code]
    diagnostic = result.diagnostics[0]
    assert diagnostic.path == "source.py"
    assert diagnostic.severity == "error"
    assert str(tmp_path) not in diagnostic.message


@pytest.mark.parametrize("is_directory", [False, True])
def test_unavailable_file_is_a_local_error(tmp_path: Path, is_directory: bool) -> None:
    path = tmp_path / "missing.py"
    if is_directory:
        path.mkdir()
    result = parse_file(SourceFile("missing.py", path))
    assert result.tree is None
    assert [d.code for d in result.diagnostics] == ["read_error"]


def test_read_permission_error_is_local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = source_file(tmp_path, b"pass\n")

    def denied(*args: Any, **kwargs: Any) -> Any:
        raise PermissionError("private path")

    monkeypatch.setattr(os, "open", denied)
    result = parse_file(source)
    assert [d.code for d in result.diagnostics] == ["read_error"]
    assert "private" not in result.diagnostics[0].message


def test_parser_recursion_limit_is_local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = source_file(tmp_path, b"pass\n")

    def limited(*args: Any, **kwargs: Any) -> Any:
        raise RecursionError("parser stack limit")

    with monkeypatch.context() as patch:
        patch.setattr(ast, "parse", limited)
        result = parse_file(source)
    assert [d.code for d in result.diagnostics] == ["parse_limit"]


def test_top_level_code_and_imports_are_never_executed(tmp_path: Path) -> None:
    sentinel = tmp_path / "executed"
    content = (
        f"from pathlib import Path\nPath({str(sentinel)!r}).touch()\n"
        "import nonexistent_dependency\nraise RuntimeError('must not execute')\n"
    )
    result = parse_file(source_file(tmp_path, content.encode()))
    assert isinstance(result.tree, ast.Module)
    assert not sentinel.exists()


def test_unicode_syntax_position_uses_utf8_offset(tmp_path: Path) -> None:
    content = "é = )\n"
    result = parse_file(source_file(tmp_path, content.encode()))
    assert [d.code for d in result.diagnostics] == ["syntax_error"]
    assert result.diagnostics[0].line == 1
    assert result.diagnostics[0].column_utf8 == len("é = ".encode())


def test_source_size_limit_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("python_code_analyzer.parsing.MAX_SOURCE_BYTES", 8)
    assert parse_file(source_file(tmp_path, b"pass    ")).tree is not None
    rejected = parse_file(source_file(tmp_path, b"pass     "))
    assert [item.code for item in rejected.diagnostics] == ["source_too_large"]
