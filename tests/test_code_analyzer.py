"""Unit tests for backend/code_analyzer.py (Phase 2)."""

from backend.code_analyzer import analyze_python_file, analyze_repository


def test_simple_import_extraction() -> None:
    code = "import os\nimport numpy as np\n"
    res = analyze_python_file("a.py", code)
    assert res["status"] == "success"
    assert len(res["imports"]) == 2
    assert res["imports"][0]["module"] == "os"
    assert res["imports"][1]["aliases"] == {"numpy": "np"}


def test_multiple_from_import_extraction() -> None:
    code = "from services.auth import authenticate, logout as sign_out\n"
    res = analyze_python_file("a.py", code)
    imp = res["imports"][0]
    assert imp["module"] == "services.auth"
    assert imp["names"] == ["authenticate", "logout"]
    assert imp["aliases"] == {"logout": "sign_out"}
    assert imp["import_type"] == "from_import"


def test_function_and_parameter_extraction() -> None:
    code = (
        "def authenticate(username: str, password: str) -> bool:\n"
        '    """Verify user credentials."""\n'
        "    return True\n"
    )
    res = analyze_python_file("auth.py", code)
    assert len(res["functions"]) == 1
    fn = res["functions"][0]
    assert fn["name"] == "authenticate"
    assert fn["parameters"] == ["username", "password"]
    assert fn["return_annotation"] == "bool"
    assert fn["docstring"] == "Verify user credentials."
    assert fn["line_start"] == 1
    assert fn["line_end"] == 3
    assert fn["is_async"] is False


def test_async_function_extraction() -> None:
    code = "async def fetch_data(url):\n    return None\n"
    res = analyze_python_file("net.py", code)
    assert res["functions"][0]["is_async"] is True


def test_class_method_and_inheritance_extraction() -> None:
    code = (
        "class AdminUser(User):\n"
        '    """Admin user model."""\n'
        "    @staticmethod\n"
        "    def role():\n"
        "        return 'admin'\n"
    )
    res = analyze_python_file("models.py", code)
    assert len(res["classes"]) == 1
    cls = res["classes"][0]
    assert cls["name"] == "AdminUser"
    assert cls["base_classes"] == ["User"]
    assert cls["docstring"] == "Admin user model."
    assert len(res["methods"]) == 1
    method = res["methods"][0]
    assert method["name"] == "role"
    assert method["parent_class"] == "AdminUser"
    assert method["method_kind"] == "staticmethod"
    assert method["decorators"] == ["staticmethod"]
    assert res["inheritance"] == [
        {"child_class": "AdminUser", "parent_class": "User", "file_path": "models.py", "line": 1}
    ]


def test_function_call_and_decorator_extraction() -> None:
    code = (
        "@login_required\n"
        "def dashboard():\n"
        "    db.connect()\n"
        "    authenticate()\n"
    )
    res = analyze_python_file("views.py", code)
    assert res["functions"][0]["decorators"] == ["login_required"]
    calls = res["function_calls"]
    assert [c["name"] for c in calls] == ["connect", "authenticate"]
    assert calls[0]["call_expression"] == "db.connect"
    assert calls[0]["enclosing_scope"] == "dashboard"


def test_module_docstring_extraction() -> None:
    code = '"""Top-level module docstring."""\nx = 1\n'
    res = analyze_python_file("mod.py", code)
    assert res["module_docstring"] == "Top-level module docstring."


def test_syntax_error_handling() -> None:
    code = "def broken(:\n    pass\n"
    res = analyze_python_file("broken.py", code)
    assert res["status"] == "error"
    assert "SyntaxError" in res["error"]


def test_empty_file_handling() -> None:
    res = analyze_python_file("empty.py", "")
    assert res["status"] == "success"
    assert res["statistics"]["total_lines"] == 0
    assert res["functions"] == []


def test_repository_level_analysis_and_statistics() -> None:
    files = [
        {"file_path": "ok.py", "source_code": "import os\ndef f():\n    pass\n"},
        {"file_path": "bad.py", "source_code": "def (:\n"},
    ]
    repo_res = analyze_repository(files)
    stats = repo_res["statistics"]
    assert stats["total_python_files"] == 2
    assert stats["successful_files"] == 1
    assert stats["failed_files"] == 1
    assert stats["total_imports"] == 1
    assert stats["total_functions"] == 1
