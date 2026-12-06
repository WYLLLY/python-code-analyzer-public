"""Filesystem-derived module identities; no runtime import machinery."""

import keyword
import sys
from collections import defaultdict
from pathlib import Path

from python_code_analyzer.models import (
    AnalysisError,
    Diagnostic,
    ModuleIndex,
    ModuleInfo,
    SourceFile,
)


def source_roots_for(root: Path, requested: tuple[Path, ...] = ()) -> tuple[Path, ...]:
    """Validate explicit roots; their order never acts as a runtime search path."""
    if not requested:
        src = root / "src"
        return (root, src) if src.is_dir() and not src.is_symlink() else (root,)
    roots: set[Path] = set()
    for value in requested:
        candidate = root / value
        try:
            relative = candidate.relative_to(root)
            current = root
            for part in relative.parts:
                current /= part
                if current.is_symlink():
                    raise AnalysisError("Source roots must not contain symbolic links.")
            resolved = candidate.resolve(strict=True)
            if not resolved.is_relative_to(root) or not resolved.is_dir():
                raise AnalysisError("Source roots must be directories inside the analysis root.")
        except (OSError, ValueError, RuntimeError) as exc:
            raise AnalysisError(
                "Source roots must be available directories inside the analysis root."
            ) from exc
        roots.add(resolved)
    return tuple(sorted(roots))


def _identity(source: SourceFile, roots: tuple[Path, ...]) -> ModuleInfo:
    matching = [root for root in roots if source.path.is_relative_to(root)]
    if not matching:
        return ModuleInfo(source, None, None, False, None)
    root = max(matching, key=lambda item: len(item.parts))
    relative = source.path.relative_to(root)
    is_package = relative.name == "__init__.py"
    parts = relative.parts[:-1] if is_package else (*relative.parts[:-1], relative.stem)
    if not parts or any(not p.isidentifier() or keyword.iskeyword(p) for p in parts):
        return ModuleInfo(source, None, None, is_package, root)
    name = ".".join(parts)
    return ModuleInfo(source, name, name if is_package else ".".join(parts[:-1]), is_package, root)


def build_module_index(
    sources: tuple[SourceFile, ...], source_roots: tuple[Path, ...]
) -> ModuleIndex:
    modules = tuple(
        _identity(source, source_roots) for source in sorted(sources, key=lambda s: s.id)
    )
    candidates: dict[str, list[ModuleInfo]] = defaultdict(list)
    portions: dict[str, set[Path]] = defaultdict(set)
    owners: dict[str, str] = {}
    diagnostics: list[Diagnostic] = []
    for module in modules:
        if module.name is None:
            diagnostics.append(
                Diagnostic(
                    "module_context_unknown",
                    "warning",
                    module.source.id,
                    "No importable module identity within the selected source roots.",
                )
            )
            continue
        candidates[module.name].append(module)
        parts = module.name.split(".")
        directories = parts if module.is_package else parts[:-1]
        for length in range(1, len(directories) + 1):
            prefix = ".".join(directories[:length])
            if module.source_root is not None:
                portions[prefix].add(module.source_root)
            owners.setdefault(prefix, module.source.id)
        owners.setdefault(parts[0], module.source.id)

    ambiguous: set[str] = set()
    for name, matches in sorted(candidates.items()):
        code = None
        if len(matches) > 1 or (not matches[0].is_package and name in portions):
            code = "module_collision"
        elif matches[0].is_package and len(portions[name]) > 1:
            code = "package_namespace_conflict"
        if code:
            ambiguous.add(name)
            diagnostics.append(
                Diagnostic(
                    code,
                    "warning",
                    matches[0].source.id,
                    f"Module prefix '{name}' is ambiguous across files or source roots.",
                )
            )
    for top in sorted(owners.keys() & sys.stdlib_module_names):
        if "." not in top:
            ambiguous.add(top)
            diagnostics.append(
                Diagnostic(
                    "stdlib_shadowing",
                    "warning",
                    owners[top],
                    f"Local prefix '{top}' collides with a standard-library name.",
                )
            )
    return ModuleIndex(
        modules=modules,
        by_name={name: tuple(matches) for name, matches in sorted(candidates.items())},
        by_id={module.source.id: module for module in modules},
        namespaces=frozenset(portions.keys() - candidates.keys()),
        ambiguous=frozenset(ambiguous),
        diagnostics=tuple(sorted(diagnostics, key=lambda d: (d.path, d.code, d.message))),
    )
