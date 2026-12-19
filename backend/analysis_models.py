"""Structured data schemas for Phase 2 Python AST code analysis."""

from typing import Any, Optional


def make_empty_file_analysis(
    file_path: str,
    status: str = "success",
    error: Optional[str] = None,
    total_lines: int = 0,
) -> dict[str, Any]:
    """Create a consistent file-analysis result dictionary."""
    return {
        "file_path": file_path,
        "language": "Python",
        "status": status,
        "error": error,
        "module_docstring": None,
        "imports": [],
        "functions": [],
        "classes": [],
        "methods": [],
        "function_calls": [],
        "inheritance": [],
        "statistics": {
            "total_lines": total_lines,
            "total_functions": 0,
            "total_classes": 0,
            "total_methods": 0,
            "total_imports": 0,
            "total_function_calls": 0,
            "total_inheritance": 0,
        },
    }
