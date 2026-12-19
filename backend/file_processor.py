"""Source file retrieval and safe decoding for Python files from GitHub."""

import base64
import binascii
from typing import Any

from backend.github_reader import GitHubAPIError, _github_get
from config import (
    GITHUB_API_BASE_URL,
    MAX_PYTHON_FILES_TO_ANALYZE,
    MAX_PYTHON_FILE_SIZE_BYTES,
)


def identify_python_files(filtered_files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return only .py files from the filtered repository file inventory."""
    return [
        f for f in filtered_files
        if f.get("extension") == ".py" and f.get("type") == "blob"
    ]


def decode_github_content(encoded_content: str) -> str:
    """Safely decode base64-encoded GitHub file content into UTF-8 text."""
    try:
        raw_bytes = base64.b64decode(encoded_content, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Failed to base64-decode file content: {exc}") from exc

    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"File is not valid UTF-8 text: {exc}") from exc


def fetch_python_file_content(
    owner: str,
    repo: str,
    file_path: str,
    branch: str,
) -> str:
    """Retrieve and decode a single Python file's source code via GitHub Contents API."""
    url = f"{GITHUB_API_BASE_URL}/repos/{owner}/{repo}/contents/{file_path}"
    data = _github_get(url, params={"ref": branch})

    if isinstance(data, list):
        raise ValueError(f"Expected file content for '{file_path}', but received a directory listing.")

    encoding = data.get("encoding", "")
    content = data.get("content")
    if content is None:
        raise ValueError(f"No content returned by GitHub for '{file_path}'.")

    if encoding == "base64":
        return decode_github_content(content)
    if encoding == "utf-8" or encoding == "":
        return str(content)

    raise ValueError(f"Unsupported content encoding '{encoding}' for '{file_path}'.")


def retrieve_python_sources(
    owner: str,
    repo: str,
    branch: str,
    filtered_files: list[dict[str, Any]],
    max_files: int = MAX_PYTHON_FILES_TO_ANALYZE,
    max_size_bytes: int = MAX_PYTHON_FILE_SIZE_BYTES,
) -> dict[str, Any]:
    """Identify and retrieve Python source files from GitHub with size and count limits.

    Returns a dictionary with:
    - python_files: list of successfully retrieved {file_path, source_code, size}
    - skipped_files: list of {file_path, reason}
    - failed_files: list of {file_path, error}
    - total_discovered: total .py files found in inventory
    """
    discovered = identify_python_files(filtered_files)
    python_files: list[dict[str, Any]] = []
    skipped_files: list[dict[str, str]] = []
    failed_files: list[dict[str, str]] = []

    for idx, file_info in enumerate(discovered):
        file_path = file_info["path"]
        file_size = file_info.get("size")

        if idx >= max_files:
            skipped_files.append({
                "file_path": file_path,
                "reason": f"Exceeded maximum analysis limit of {max_files} Python files.",
            })
            continue

        if file_size is not None and file_size > max_size_bytes:
            skipped_files.append({
                "file_path": file_path,
                "reason": f"File size ({file_size:,} bytes) exceeds {max_size_bytes:,} byte limit.",
            })
            continue

        try:
            source_code = fetch_python_file_content(owner, repo, file_path, branch)
            python_files.append({
                "file_path": file_path,
                "source_code": source_code,
                "size": file_size if file_size is not None else len(source_code.encode("utf-8")),
            })
        except GitHubAPIError as exc:
            failed_files.append({"file_path": file_path, "error": exc.message})
            if exc.status_code == 403 and "rate limit" in exc.message.lower():
                break
        except ValueError as exc:
            failed_files.append({"file_path": file_path, "error": str(exc)})

    return {
        "total_discovered": len(discovered),
        "python_files": python_files,
        "skipped_files": skipped_files,
        "failed_files": failed_files,
    }
