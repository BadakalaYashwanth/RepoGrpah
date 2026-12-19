"""Dependency resolution engine for Phase 3 of RepoGraph AI."""

import posixpath
import sys
from typing import Any, Optional

_STDLIB_MODULES: frozenset[str] = getattr(sys, "stdlib_module_names", frozenset())


def _file_path_to_module(file_path: str) -> str:
    """Convert a repository-relative Python file path to a dotted module name."""
    norm = file_path.replace("\\", "/").lstrip("/")
    if norm.endswith("/__init__.py"):
        norm = norm[: -len("/__init__.py")]
    elif norm == "__init__.py":
        return ""
    elif norm.endswith(".py"):
        norm = norm[:-3]
    return norm.replace("/", ".")


def _build_module_index(file_results: list[dict[str, Any]]) -> dict[str, str]:
    """Map dotted module names to repository-relative file paths."""
    index: dict[str, str] = {}
    for item in file_results:
        path = item.get("file_path", "")
        if not path:
            continue
        mod = _file_path_to_module(path)
        if mod:
            index[mod] = path
    return index


def _resolve_relative_module(source_file: str, raw_module: str) -> str:
    """Resolve a relative import (leading dots) against the source file's package."""
    leading_dots = len(raw_module) - len(raw_module.lstrip("."))
    remainder = raw_module[leading_dots:]

    source_dir = posixpath.dirname(source_file.replace("\\", "/"))
    parts = [p for p in source_dir.split("/") if p]

    # 1 dot = current package; 2 dots = parent package, etc.
    up_levels = leading_dots - 1
    if up_levels > len(parts):
        return ""
    base_parts = parts[: len(parts) - up_levels] if up_levels > 0 else parts
    if remainder:
        base_parts.extend(remainder.split("."))
    return ".".join(base_parts)


def _resolve_import_target(
    source_file: str,
    imp: dict[str, Any],
    module_index: dict[str, str],
) -> tuple[Optional[str], str]:
    """Resolve an import dict to (target_file_path, classification).

    classification is one of: 'resolved', 'stdlib', 'external'.
    """
    raw_module = imp.get("module", "")
    import_type = imp.get("import_type", "import")
    names = imp.get("names", [])

    if raw_module.startswith("."):
        resolved_mod = _resolve_relative_module(source_file, raw_module)
        if resolved_mod and resolved_mod in module_index:
            return module_index[resolved_mod], "resolved"
        if import_type == "from_import" and len(names) == 1:
            candidate = f"{resolved_mod}.{names[0]}" if resolved_mod else names[0]
            if candidate in module_index:
                return module_index[candidate], "resolved"
        return None, "external"

    if raw_module in module_index:
        return module_index[raw_module], "resolved"

    if import_type == "from_import":
        for name in names:
            sub_mod = f"{raw_module}.{name}" if raw_module else name
            if sub_mod in module_index:
                return module_index[sub_mod], "resolved"

    top_level = raw_module.split(".")[0] if raw_module else ""
    if top_level in _STDLIB_MODULES:
        return None, "stdlib"
    return None, "external"


def analyze_dependencies(repository_analysis: dict[str, Any]) -> dict[str, Any]:
    """Analyze Phase 2 AST results to extract internal and unresolved dependencies."""
    file_results = repository_analysis.get("file_results", [])
    module_index = _build_module_index(file_results)

    # Index local definitions per file: file_path -> {name: kind}
    local_defs: dict[str, dict[str, str]] = {}
    for fr in file_results:
        fp = fr.get("file_path", "")
        defs: dict[str, str] = {}
        for fn in fr.get("functions", []):
            defs[fn["name"]] = "function"
        for cls in fr.get("classes", []):
            defs[cls["name"]] = "class"
        local_defs[fp] = defs

    # Track imported symbols per file: file_path -> {local_name: (target_file, original_name)}
    imported_symbols: dict[str, dict[str, tuple[str, str]]] = {}

    dependencies: list[dict[str, Any]] = []
    unresolved_imports: list[dict[str, Any]] = []
    unresolved_calls: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str, int]] = set()

    def _add_dep(dep: dict[str, Any]) -> None:
        key = (dep["source_id"], dep["target_id"], dep["relationship_type"], dep["source_line"])
        if key not in seen_edges:
            seen_edges.add(key)
            dependencies.append(dep)

    # 1. File-level import dependencies
    for fr in file_results:
        source_file = fr.get("file_path", "")
        imported_symbols[source_file] = {}

        for imp in fr.get("imports", []):
            target_file, classification = _resolve_import_target(source_file, imp, module_index)
            line = imp.get("line", 0)
            raw_mod = imp.get("module", "")
            names = imp.get("names", [])
            aliases = imp.get("aliases", {})

            if target_file and target_file != source_file:
                evidence = (
                    f"from {raw_mod} import {', '.join(names)}"
                    if imp.get("import_type") == "from_import"
                    else f"import {raw_mod}"
                )
                _add_dep({
                    "source_id": source_file,
                    "target_id": target_file,
                    "relationship_type": "imports",
                    "source_file": source_file,
                    "target_file": target_file,
                    "source_line": line,
                    "evidence": evidence,
                    "resolution_status": "resolved",
                })
                for name in names:
                    local_name = aliases.get(name, name)
                    imported_symbols[source_file][local_name] = (target_file, name)
            elif target_file is None:
                unresolved_imports.append({
                    "source_file": source_file,
                    "module": raw_mod,
                    "names": names,
                    "line": line,
                    "classification": classification,
                })

    # 2. Inheritance relationships
    for fr in file_results:
        source_file = fr.get("file_path", "")
        for inh in fr.get("inheritance", []):
            child = inh["child_class"]
            parent = inh["parent_class"]
            parent_base = parent.split(".")[-1]
            line = inh.get("line", 0)

            target_file: Optional[str] = None
            if parent_base in local_defs.get(source_file, {}):
                target_file = source_file
            elif parent_base in imported_symbols.get(source_file, {}):
                target_file = imported_symbols[source_file][parent_base][0]

            if target_file:
                _add_dep({
                    "source_id": source_file,
                    "target_id": target_file,
                    "relationship_type": "inherits",
                    "source_file": source_file,
                    "target_file": target_file,
                    "source_line": line,
                    "evidence": f"class {child}({parent})",
                    "resolution_status": "resolved",
                })

    # 3. Function-level call dependencies
    for fr in file_results:
        source_file = fr.get("file_path", "")
        for call in fr.get("function_calls", []):
            called_name = call.get("name", "")
            call_expr = call.get("call_expression", called_name)
            line = call.get("line", 0)
            scope = call.get("enclosing_scope", "<module>")

            if called_name in local_defs.get(source_file, {}):
                _add_dep({
                    "source_id": source_file,
                    "target_id": source_file,
                    "relationship_type": "calls",
                    "source_file": source_file,
                    "target_file": source_file,
                    "source_line": line,
                    "evidence": f"{scope} -> {call_expr}()",
                    "resolution_status": "resolved",
                })
            elif called_name in imported_symbols.get(source_file, {}):
                target_file, orig_name = imported_symbols[source_file][called_name]
                _add_dep({
                    "source_id": source_file,
                    "target_id": target_file,
                    "relationship_type": "calls",
                    "source_file": source_file,
                    "target_file": target_file,
                    "source_line": line,
                    "evidence": f"{scope} -> {orig_name}()",
                    "resolution_status": "resolved",
                })
            else:
                unresolved_calls.append({
                    "source_file": source_file,
                    "call_expression": call_expr,
                    "enclosing_scope": scope,
                    "line": line,
                })

    return {
        "dependencies": dependencies,
        "unresolved_imports": unresolved_imports,
        "unresolved_calls": unresolved_calls,
    }
