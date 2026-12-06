"""Extract import facts and resolve them against the filesystem index only."""

import ast
import sys

from python_code_analyzer.models import (
    Diagnostic,
    ImportClassification,
    ImportReference,
    ImportTarget,
    ModuleIndex,
    ModuleInfo,
    ResolutionResult,
    ResolvedImport,
    SourceFile,
)


def extract_imports(source: SourceFile, tree: ast.Module) -> tuple[ImportReference, ...]:
    references: list[ImportReference] = []
    pending: list[ast.AST] = [tree]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Import):
            references.append(
                ImportReference(
                    source.id,
                    "import",
                    None,
                    tuple(alias.name for alias in node.names),
                    0,
                    node.lineno,
                    node.col_offset,
                )
            )
        elif isinstance(node, ast.ImportFrom):
            references.append(
                ImportReference(
                    source.id,
                    "from",
                    node.module,
                    tuple(alias.name for alias in node.names),
                    node.level,
                    node.lineno,
                    node.col_offset,
                )
            )
        elif isinstance(node, ast.Call):
            function = node.func
            dynamic = (isinstance(function, ast.Name) and function.id == "__import__") or (
                isinstance(function, ast.Attribute)
                and function.attr == "import_module"
                and isinstance(function.value, ast.Name)
                and function.value.id == "importlib"
            )
            if dynamic:
                literal = None
                if node.args and isinstance(node.args[0], ast.Constant):
                    if isinstance(node.args[0].value, str):
                        literal = node.args[0].value
                references.append(
                    ImportReference(
                        source.id,
                        "dynamic",
                        literal,
                        (),
                        0,
                        node.lineno,
                        node.col_offset,
                    )
                )
        pending.extend(reversed(list(ast.iter_child_nodes(node))))
    return tuple(
        sorted(
            references,
            key=lambda r: (
                r.line,
                r.column_utf8,
                r.kind,
                r.module or "",
                r.names,
            ),
        )
    )


def _lookup(name: str, index: ModuleIndex) -> tuple[ImportClassification, tuple[ModuleInfo, ...]]:
    parts = name.split(".")
    if any(".".join(parts[:n]) in index.ambiguous for n in range(1, len(parts) + 1)):
        return "ambiguous", ()
    if name in index.by_name:
        return "internal", index.by_name[name]
    if name in index.namespaces:
        return "namespace", ()
    top = parts[0]
    if top in index.by_name or top in index.namespaces:
        return "unresolved", ()
    if top in sys.stdlib_module_names:
        return "stdlib", ()
    return "external", ()


def _diagnostic(ref: ImportReference, code: str, message: str) -> Diagnostic:
    return Diagnostic(code, "warning", ref.source_id, message, ref.line, ref.column_utf8)


def _absolute_base(ref: ImportReference, index: ModuleIndex) -> str | None:
    if not ref.level:
        return ref.module or ""
    context = index.by_id.get(ref.source_id)
    if context is None or not context.package:
        return None
    parts = context.package.split(".")
    if ref.level > len(parts):
        return None
    parts = parts[: len(parts) - ref.level + 1]
    if ref.module:
        parts.append(ref.module)
    return ".".join(parts)


def _resolve_from(
    ref: ImportReference, member: str, index: ModuleIndex
) -> tuple[ResolvedImport, list[Diagnostic]]:
    base = _absolute_base(ref, index)
    if base is None:
        return ResolvedImport(
            ref, ref.module or ".", "unresolved", reason="Invalid package context."
        ), [
            _diagnostic(
                ref, "invalid_relative_import", "Relative import has no valid package context."
            )
        ]
    requested = f"{base}.{member}"
    classification, matches = _lookup(base, index)
    targets: list[ImportTarget] = []
    diagnostics: list[Diagnostic] = []
    if matches:
        implicit_self = (
            ref.level > 0 and ref.module is None and matches[0].source.id == ref.source_id
        )
        if not implicit_self:
            targets.append(ImportTarget(matches[0].source.id, "certain"))
    if member == "*":
        diagnostics.append(_diagnostic(ref, "star_import", "Star import symbols are not expanded."))
    elif classification == "namespace" or (matches and matches[0].is_package):
        child_classification, children = _lookup(requested, index)
        if child_classification == "internal":
            targets.append(ImportTarget(children[0].source.id, "candidate"))
            diagnostics.append(
                _diagnostic(
                    ref,
                    "from_member_candidate",
                    f"'{requested}' may be a submodule or an attribute/re-export.",
                )
            )
            classification = "internal"
        elif child_classification == "ambiguous":
            classification = "ambiguous"
        elif classification == "namespace" and child_classification != "namespace":
            classification = "unresolved"
    return ResolvedImport(
        ref,
        requested,
        classification,
        tuple(targets),
        "Static from-import; exported symbols and runtime binding are not evaluated.",
    ), diagnostics


def resolve_imports(
    references: tuple[ImportReference, ...], index: ModuleIndex
) -> ResolutionResult:
    resolved: list[ResolvedImport] = []
    diagnostics: list[Diagnostic] = []
    for ref in sorted(
        references,
        key=lambda r: (
            r.source_id,
            r.line,
            r.column_utf8,
            r.kind,
            r.module or "",
            r.names,
        ),
    ):
        if ref.kind == "dynamic":
            items = [
                ResolvedImport(
                    ref,
                    ref.module or "<dynamic>",
                    "dynamic",
                    reason="Dynamic import hint only; aliases and runtime binding are not evaluated.",
                )
            ]
        elif ref.kind == "import":
            items = []
            for name in ref.names:
                classification, matches = _lookup(name, index)
                targets = tuple(ImportTarget(m.source.id, "certain") for m in matches)
                items.append(
                    ResolvedImport(
                        ref,
                        name,
                        classification,
                        targets,
                        "Filesystem index; no runtime search.",
                    )
                )
        else:
            items = []
            for member in ref.names:
                item, notes = _resolve_from(ref, member, index)
                diagnostics.extend(notes)
                items.append(item)
        for item in items:
            resolved.append(item)
            # Invalid-relative diagnostics already explain their unresolved result.
            if ref.kind == "from" and ref.level and _absolute_base(ref, index) is None:
                continue
            messages = {
                "external": (
                    "external_import",
                    "External or absent module; environment not inspected.",
                ),
                "unresolved": ("unresolved_import", "Local reference could not be resolved."),
                "ambiguous": (
                    "ambiguous_import",
                    "Reference is ambiguous; no arbitrary target chosen.",
                ),
                "dynamic": ("dynamic_import", "Dynamic import is not resolved statically."),
            }
            if item.classification in messages:
                code, message = messages[item.classification]
                diagnostics.append(_diagnostic(ref, code, f"{item.requested}: {message}"))
    return ResolutionResult(
        tuple(resolved),
        tuple(
            sorted(
                diagnostics,
                key=lambda d: (
                    d.path,
                    d.line or 0,
                    d.column_utf8 or 0,
                    d.code,
                    d.message,
                ),
            )
        ),
    )
