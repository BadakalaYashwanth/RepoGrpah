"""AST-based Python source code analyzer for RepoGraph AI."""

import ast
from typing import Any, Optional

from backend.analysis_models import make_empty_file_analysis


def _unparse_node(node: Optional[ast.AST]) -> Optional[str]:
    """Safely convert an AST node back to source text."""
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _extract_parameters(args: ast.arguments) -> list[str]:
    """Extract parameter names from an AST arguments node."""
    params: list[str] = []
    for arg in getattr(args, "posonlyargs", []):
        params.append(arg.arg)
    for arg in args.args:
        params.append(arg.arg)
    if args.vararg:
        params.append(f"*{args.vararg.arg}")
    for arg in args.kwonlyargs:
        params.append(arg.arg)
    if args.kwarg:
        params.append(f"**{args.kwarg.arg}")
    return params


def _extract_decorators(decorator_list: list[ast.expr]) -> list[str]:
    """Extract decorator names/expressions from a decorator list."""
    decorators: list[str] = []
    for dec in decorator_list:
        text = _unparse_node(dec)
        if text:
            decorators.append(text)
    return decorators


def _classify_method_kind(decorators: list[str]) -> str:
    """Classify a class method based on its decorators."""
    for dec in decorators:
        base = dec.split("(")[0].strip()
        if base == "staticmethod":
            return "staticmethod"
        if base == "classmethod":
            return "classmethod"
        if base == "property":
            return "property"
    return "instance"


class _PythonASTVisitor(ast.NodeVisitor):
    """AST visitor that extracts structural elements with scope tracking."""

    def __init__(self, file_path: str) -> None:
        self.file_path = file_path
        self.imports: list[dict[str, Any]] = []
        self.functions: list[dict[str, Any]] = []
        self.classes: list[dict[str, Any]] = []
        self.methods: list[dict[str, Any]] = []
        self.function_calls: list[dict[str, Any]] = []
        self.inheritance: list[dict[str, Any]] = []

        self._class_stack: list[dict[str, Any]] = []
        self._scope_stack: list[str] = []

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append({
                "module": alias.name,
                "names": [alias.name],
                "aliases": {alias.name: alias.asname} if alias.asname else {},
                "import_type": "import",
                "file_path": self.file_path,
                "line": node.lineno,
            })

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module_name = node.module or ""
        if node.level > 0:
            module_name = "." * node.level + module_name

        imported_names = [alias.name for alias in node.names]
        aliases = {alias.name: alias.asname for alias in node.names if alias.asname}

        self.imports.append({
            "module": module_name,
            "names": imported_names,
            "aliases": aliases,
            "import_type": "from_import",
            "file_path": self.file_path,
            "line": node.lineno,
        })

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        base_classes = [b for b in (_unparse_node(base) for base in node.bases) if b]
        decorators = _extract_decorators(node.decorator_list)
        docstring = ast.get_docstring(node)

        for base_name in base_classes:
            self.inheritance.append({
                "child_class": node.name,
                "parent_class": base_name,
                "file_path": self.file_path,
                "line": node.lineno,
            })

        class_info: dict[str, Any] = {
            "name": node.name,
            "file_path": self.file_path,
            "line_start": node.lineno,
            "line_end": getattr(node, "end_lineno", node.lineno),
            "base_classes": base_classes,
            "decorators": decorators,
            "docstring": docstring,
            "methods": [],
        }
        self.classes.append(class_info)

        self._class_stack.append(class_info)
        self._scope_stack.append(node.name)
        self.generic_visit(node)
        self._scope_stack.pop()
        self._class_stack.pop()

    def _visit_function_like(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool) -> None:
        params = _extract_parameters(node.args)
        decorators = _extract_decorators(node.decorator_list)
        return_annotation = _unparse_node(node.returns)
        docstring = ast.get_docstring(node)
        line_end = getattr(node, "end_lineno", node.lineno)

        if self._class_stack and self._scope_stack and self._scope_stack[-1] == self._class_stack[-1]["name"]:
            parent_class = self._class_stack[-1]["name"]
            method_info = {
                "name": node.name,
                "parent_class": parent_class,
                "file_path": self.file_path,
                "line_start": node.lineno,
                "line_end": line_end,
                "parameters": params,
                "decorators": decorators,
                "method_kind": _classify_method_kind(decorators),
                "return_annotation": return_annotation,
                "docstring": docstring,
                "is_async": is_async,
            }
            self.methods.append(method_info)
            self._class_stack[-1]["methods"].append(method_info)
            scope_name = f"{parent_class}.{node.name}"
        else:
            func_info = {
                "name": node.name,
                "file_path": self.file_path,
                "line_start": node.lineno,
                "line_end": line_end,
                "parameters": params,
                "decorators": decorators,
                "return_annotation": return_annotation,
                "docstring": docstring,
                "is_async": is_async,
            }
            self.functions.append(func_info)
            scope_name = node.name

        self._scope_stack.append(scope_name)
        self.generic_visit(node)
        self._scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function_like(node, is_async=False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function_like(node, is_async=True)

    def visit_Call(self, node: ast.Call) -> None:
        call_expr = _unparse_node(node.func) or "<unknown>"
        if isinstance(node.func, ast.Name):
            called_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            called_name = node.func.attr
        else:
            called_name = call_expr

        enclosing_scope = self._scope_stack[-1] if self._scope_stack else "<module>"
        self.function_calls.append({
            "name": called_name,
            "call_expression": call_expr,
            "file_path": self.file_path,
            "line": node.lineno,
            "enclosing_scope": enclosing_scope,
        })
        self.generic_visit(node)


def analyze_python_file(file_path: str, source_code: Optional[str]) -> dict[str, Any]:
    """Parse a Python source file using AST and return structured analysis results."""
    if source_code is None or not isinstance(source_code, str):
        return make_empty_file_analysis(
            file_path=file_path,
            status="error",
            error="Missing or invalid source code.",
        )

    total_lines = len(source_code.splitlines())
    if not source_code.strip():
        return make_empty_file_analysis(
            file_path=file_path,
            status="success",
            total_lines=total_lines,
        )

    try:
        tree = ast.parse(source_code, filename=file_path)
    except (SyntaxError, IndentationError) as exc:
        return make_empty_file_analysis(
            file_path=file_path,
            status="error",
            error=f"{type(exc).__name__} at line {exc.lineno}: {exc.msg}",
            total_lines=total_lines,
        )
    except Exception as exc:
        return make_empty_file_analysis(
            file_path=file_path,
            status="error",
            error=f"Unexpected parse error: {exc}",
            total_lines=total_lines,
        )

    visitor = _PythonASTVisitor(file_path=file_path)
    visitor.visit(tree)

    result = make_empty_file_analysis(
        file_path=file_path,
        status="success",
        total_lines=total_lines,
    )
    result["module_docstring"] = ast.get_docstring(tree)
    result["imports"] = visitor.imports
    result["functions"] = visitor.functions
    result["classes"] = visitor.classes
    result["methods"] = visitor.methods
    result["function_calls"] = visitor.function_calls
    result["inheritance"] = visitor.inheritance
    result["statistics"] = {
        "total_lines": total_lines,
        "total_functions": len(visitor.functions),
        "total_classes": len(visitor.classes),
        "total_methods": len(visitor.methods),
        "total_imports": len(visitor.imports),
        "total_function_calls": len(visitor.function_calls),
        "total_inheritance": len(visitor.inheritance),
    }
    return result


def analyze_repository(python_files: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze all retrieved Python files and aggregate repository-level statistics."""
    file_results: list[dict[str, Any]] = []
    source_map: dict[str, str] = {}

    successful_files = 0
    failed_files = 0
    all_imports: list[dict[str, Any]] = []
    all_functions: list[dict[str, Any]] = []
    all_classes: list[dict[str, Any]] = []
    all_methods: list[dict[str, Any]] = []
    all_calls: list[dict[str, Any]] = []
    all_inheritance: list[dict[str, Any]] = []

    for item in python_files:
        file_path = item["file_path"]
        source_code = item.get("source_code")
        if isinstance(source_code, str):
            source_map[file_path] = source_code

        analysis = analyze_python_file(file_path, source_code)
        file_results.append(analysis)

        if analysis["status"] == "success":
            successful_files += 1
        else:
            failed_files += 1

        all_imports.extend(analysis["imports"])
        all_functions.extend(analysis["functions"])
        all_classes.extend(analysis["classes"])
        all_methods.extend(analysis["methods"])
        all_calls.extend(analysis["function_calls"])
        all_inheritance.extend(analysis["inheritance"])

    return {
        "file_results": file_results,
        "source_map": source_map,
        "all_imports": all_imports,
        "all_functions": all_functions,
        "all_classes": all_classes,
        "all_methods": all_methods,
        "all_function_calls": all_calls,
        "all_inheritance": all_inheritance,
        "statistics": {
            "total_python_files": len(python_files),
            "successful_files": successful_files,
            "failed_files": failed_files,
            "total_imports": len(all_imports),
            "total_functions": len(all_functions),
            "total_classes": len(all_classes),
            "total_methods": len(all_methods),
            "total_function_calls": len(all_calls),
            "total_inheritance": len(all_inheritance),
        },
    }
