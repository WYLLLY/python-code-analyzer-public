"""Command-line boundary; core modules do not depend on Typer or Rich."""

from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.text import Text

from python_code_analyzer import __version__
from python_code_analyzer.analysis import analyze
from python_code_analyzer.models import AnalysisError, AnalysisOptions
from python_code_analyzer.reporting import export_json, render_text, to_json


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Inspect Python sources without importing or executing them.",
)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"Python Code Analyzer {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version.")
    ] = False,
) -> None:
    """Python Code Analyzer."""


@app.command("analyze")
def analyze_command(
    root: Annotated[
        Path, typer.Argument(help="Repository directory; defaults to the current one.")
    ] = Path("."),
    exclude: Annotated[
        list[str] | None,
        typer.Option("--exclude", help="Exclude a relative POSIX glob; repeatable."),
    ] = None,
    source_root: Annotated[
        list[Path] | None,
        typer.Option(
            "--source-root",
            help="Import root inside the repository; repeatable; no search precedence.",
        ),
    ] = None,
    max_files: Annotated[
        int | None, typer.Option(min=1, help="Limit discovered Python files.")
    ] = None,
    max_references: Annotated[
        int | None, typer.Option(min=1, help="Limit retained import references.")
    ] = None,
    output_format: Annotated[
        OutputFormat, typer.Option("--format", help="Report format: text or JSON.")
    ] = OutputFormat.TEXT,
    output: Annotated[
        Path | None, typer.Option("--output", help="Write JSON atomically to this file.")
    ] = None,
) -> None:
    """Discover and parse .py files; malformed sources produce a partial report."""
    try:
        if output is not None and output_format != OutputFormat.JSON:
            raise AnalysisError("--output requires --format json.")
        report = analyze(
            root,
            AnalysisOptions(
                excludes=tuple(exclude or ()),
                source_roots=tuple(source_root or ()),
                max_files=max_files,
                max_references=max_references,
            ),
        )
        if output is not None:
            export_json(report, output)
            Console(stderr=True, highlight=False).print(Text("JSON report written."))
        elif output_format == OutputFormat.JSON:
            typer.echo(to_json(report), nl=False)
        else:
            render_text(report)
    except AnalysisError as exc:
        Console(stderr=True, highlight=False).print(Text(f"Error: {exc}"))
        raise typer.Exit(code=2) from exc
    except MemoryError as exc:
        Console(stderr=True, highlight=False).print(Text("Error: Analysis ran out of memory."))
        raise typer.Exit(code=2) from exc
    except OSError as exc:
        Console(stderr=True, highlight=False).print(
            Text("Error: Report output could not be written.")
        )
        raise typer.Exit(code=2) from exc
    raise typer.Exit(code=1 if report.status == "partial" else 0)
