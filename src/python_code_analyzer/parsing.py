"""Read Python encodings and build an AST, without execution."""

import ast
import io
import os
import stat
import tokenize

from python_code_analyzer.models import Diagnostic, ParseResult, SourceFile

MAX_SOURCE_BYTES = 2 * 1024 * 1024


def _failure(source: SourceFile, code: str, message: str) -> ParseResult:
    return ParseResult(source, diagnostics=(Diagnostic(code, "error", source.id, message),))


def parse_file(source: SourceFile) -> ParseResult:
    """Build an unoptimized AST; malformed files do not abort the repository."""
    try:
        # Recheck the opened file, not just its earlier discovery metadata.
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
        if source.path.is_symlink():
            return _failure(source, "read_error", "Source file could not be read.")
        fd = os.open(source.path, flags)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return _failure(source, "read_error", "Source file could not be read.")
            data = stream.read(MAX_SOURCE_BYTES + 1)
        if len(data) > MAX_SOURCE_BYTES:
            return _failure(source, "source_too_large", "Source file exceeds the byte limit.")
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        with io.TextIOWrapper(io.BytesIO(data), encoding=encoding) as stream:
            text = stream.read()
    except SyntaxError as exc:
        # CPython's encoding detector also rejects null bytes in the first lines.
        if "null bytes" in exc.msg:
            return _failure(source, "syntax_error", "Python source contains null bytes.")
        return _failure(source, "encoding_error", "Python source encoding could not be decoded.")
    except UnicodeError, LookupError:
        return _failure(source, "encoding_error", "Python source encoding could not be decoded.")
    except OSError:
        return _failure(source, "read_error", "Source file could not be read.")

    try:
        tree = ast.parse(text, filename=source.id, mode="exec", type_comments=True, optimize=0)
    except SyntaxError as exc:
        column = None
        if exc.offset is not None and exc.text is not None:
            column = len(exc.text[: max(exc.offset - 1, 0)].encode("utf-8"))
        diagnostic = Diagnostic(
            "syntax_error",
            "error",
            source.id,
            exc.msg,
            exc.lineno,
            column,
        )
        return ParseResult(source, diagnostics=(diagnostic,))
    except ValueError:
        return _failure(source, "syntax_error", "Source cannot be represented as a Python AST.")
    except RecursionError:
        return _failure(source, "parse_limit", "Python parser recursion limit was reached.")
    return ParseResult(source, tree)
