"""Read Python encodings and build an AST, without execution."""

import ast
import tokenize

from python_code_analyzer.models import Diagnostic, ParseResult, SourceFile


def _failure(source: SourceFile, code: str, message: str) -> ParseResult:
    return ParseResult(source, diagnostics=(Diagnostic(code, "error", source.id, message),))


def parse_file(source: SourceFile) -> ParseResult:
    """Build an unoptimized AST; malformed files do not abort the repository."""
    try:
        with tokenize.open(source.path) as stream:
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
