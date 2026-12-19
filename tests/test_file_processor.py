"""Unit tests for backend/file_processor.py (Phase 2)."""

import base64
from unittest.mock import MagicMock, patch

from backend.file_processor import (
    decode_github_content,
    identify_python_files,
    retrieve_python_sources,
)


def test_identify_python_files() -> None:
    inventory = [
        {"path": "app.py", "extension": ".py", "type": "blob", "size": 100},
        {"path": "README.md", "extension": ".md", "type": "blob", "size": 50},
        {"path": "pkg", "extension": "(no extension)", "type": "tree"},
    ]
    py_files = identify_python_files(inventory)
    assert [f["path"] for f in py_files] == ["app.py"]


def test_decode_github_content_valid_utf8() -> None:
    raw = "print('hello')\n"
    encoded = base64.b64encode(raw.encode("utf-8")).decode("ascii")
    assert decode_github_content(encoded) == raw


@patch("backend.file_processor._github_get")
def test_retrieve_python_sources_respects_size_limit(mock_get: MagicMock) -> None:
    encoded = base64.b64encode(b"x = 1\n").decode("ascii")
    mock_get.return_value = {"encoding": "base64", "content": encoded}

    inventory = [
        {"path": "small.py", "extension": ".py", "type": "blob", "size": 10},
        {"path": "huge.py", "extension": ".py", "type": "blob", "size": 999_999},
    ]
    res = retrieve_python_sources("owner", "repo", "main", inventory, max_size_bytes=1000)
    assert res["total_discovered"] == 2
    assert len(res["python_files"]) == 1
    assert res["python_files"][0]["file_path"] == "small.py"
    assert len(res["skipped_files"]) == 1
    assert res["skipped_files"][0]["file_path"] == "huge.py"
