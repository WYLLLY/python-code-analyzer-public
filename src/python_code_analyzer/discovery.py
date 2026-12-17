"""Discover source files without importing the target repository."""

import fnmatch
import os
from pathlib import Path

from python_code_analyzer.models import AnalysisError, Diagnostic, DiscoveryResult, SourceFile

EXCLUDED_DIRECTORIES = frozenset(
    {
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
    }
)


def _excluded(relative: str, patterns: tuple[str, ...], *, directory: bool) -> bool:
    return any(
        fnmatch.fnmatchcase(relative, pattern)
        or (directory and fnmatch.fnmatchcase(relative + "/", pattern))
        for pattern in patterns
    )


def discover_files(
    root: Path, excludes: tuple[str, ...] = (), *, max_files: int | None = None
) -> DiscoveryResult:
    """Walk iteratively; preserve partial results without guessing unseen files."""
    try:
        if root.is_symlink():
            raise AnalysisError("The analysis root must not be a symbolic link.")
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise AnalysisError("The analysis root must be a directory.")
    except (OSError, RuntimeError) as exc:
        raise AnalysisError("The analysis root is unavailable.") from exc

    pending = [root]
    sources: list[SourceFile] = []
    diagnostics: list[Diagnostic] = []

    def finish() -> DiscoveryResult:
        return DiscoveryResult(
            root,
            tuple(sorted(sources, key=lambda source: source.id)),
            tuple(sorted(diagnostics, key=lambda item: (item.path, item.code, item.message))),
        )

    while pending:
        directory = pending.pop()
        try:
            with os.scandir(directory) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name)
        except OSError as exc:
            if directory == root:
                raise AnalysisError("The analysis root cannot be read.") from exc
            diagnostics.append(
                Diagnostic(
                    "discovery_error",
                    "error",
                    directory.relative_to(root).as_posix(),
                    "Directory could not be read; its file count is unknown.",
                )
            )
            continue

        for entry in entries:
            path = directory / entry.name
            relative = path.relative_to(root).as_posix()
            try:
                if entry.is_symlink():
                    diagnostics.append(
                        Diagnostic(
                            "symlink_skipped",
                            "info",
                            relative,
                            "Symbolic link was not followed.",
                        )
                    )
                    continue
                is_directory = entry.is_dir(follow_symlinks=False)
                if _excluded(relative, excludes, directory=is_directory):
                    continue
                if is_directory:
                    if entry.name not in EXCLUDED_DIRECTORIES and not entry.name.endswith(
                        ".egg-info"
                    ):
                        pending.append(path)
                elif entry.name.endswith(".py") and entry.is_file(follow_symlinks=False):
                    if max_files is not None and len(sources) >= max_files:
                        diagnostics.append(
                            Diagnostic(
                                "file_budget_exceeded",
                                "error",
                                relative,
                                "File limit reached. Remaining source inventory is incomplete.",
                            )
                        )
                        return finish()
                    sources.append(SourceFile(relative, path))
            except OSError:
                diagnostics.append(
                    Diagnostic(
                        "discovery_error",
                        "error",
                        relative,
                        "Directory entry could not be inspected.",
                    )
                )

    return finish()
