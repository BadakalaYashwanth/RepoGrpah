"""Reusable helper functions for URL parsing, formatting, and file classification."""

import posixpath
import re
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

from config import BINARY_EXTENSIONS, IGNORED_DIRECTORIES, SENSITIVE_EXTENSIONS, SENSITIVE_FILENAMES

_GITHUB_HOSTS = frozenset({"github.com", "www.github.com"})
_VALID_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def parse_github_url_parts(repo_url: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Parse a GitHub repository URL into (owner, repo, error_message).

    Returns (owner, repo, None) on success, or (None, None, error_message) on failure.
    """
    if not isinstance(repo_url, str):
        return None, None, "Repository URL must be a string."

    cleaned = repo_url.strip().rstrip("/")
    if not cleaned:
        return None, None, "Please enter a GitHub repository URL."

    parsed = urlparse(cleaned)

    if parsed.scheme not in ("http", "https"):
        return None, None, "URL must start with https:// or http://."

    hostname = (parsed.hostname or "").lower()
    if hostname not in _GITHUB_HOSTS:
        return None, None, "URL must point to github.com."

    path_parts = [part for part in parsed.path.split("/") if part]
    if len(path_parts) < 2:
        return None, None, "URL must include both owner and repository name (e.g., https://github.com/owner/repo)."
    if len(path_parts) > 2:
        return None, None, "URL must point to the repository root (e.g., https://github.com/owner/repo)."

    owner, repo = path_parts[0], path_parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]

    if not owner or not repo or owner in (".", "..") or repo in (".", ".."):
        return None, None, "Invalid GitHub owner or repository name."

    if not _VALID_SEGMENT_RE.match(owner) or not _VALID_SEGMENT_RE.match(repo):
        return None, None, "Owner or repository name contains invalid characters."

    return owner, repo, None


def extract_file_extension(file_path: str) -> str:
    """Return lowercase file extension including leading dot, or '(no extension)'."""
    basename = posixpath.basename(file_path)
    if not basename:
        return "(no extension)"
    _, ext = posixpath.splitext(basename)
    if not ext:
        return "(no extension)"
    return ext.lower()


def is_ignored_directory_path(path: str) -> bool:
    """Return True if any path segment is in IGNORED_DIRECTORIES."""
    parts = [p for p in path.split("/") if p]
    return any(part in IGNORED_DIRECTORIES for part in parts)


def is_sensitive_file(path: str) -> bool:
    """Return True if the file is a known credential, key, or environment file."""
    basename = posixpath.basename(path).lower()
    if basename in SENSITIVE_FILENAMES or basename.startswith(".env."):
        return True
    _, ext = posixpath.splitext(basename)
    return ext.lower() in SENSITIVE_EXTENSIONS


def is_binary_file(path: str) -> bool:
    """Return True if the file has a known binary extension."""
    _, ext = posixpath.splitext(posixpath.basename(path))
    return ext.lower() in BINARY_EXTENSIONS


def format_repo_size_kb(size_kb: Optional[int]) -> str:
    """Format GitHub repository size (reported in KB) into a human-readable string."""
    if size_kb is None:
        return "N/A"
    if size_kb < 1024:
        return f"{size_kb:,} KB"
    size_mb = size_kb / 1024
    if size_mb < 1024:
        return f"{size_mb:.2f} MB"
    return f"{size_mb / 1024:.2f} GB"


def format_bytes(size_bytes: Optional[int]) -> str:
    """Format byte count into a human-readable string."""
    if size_bytes is None:
        return "-"
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def format_iso_date(iso_timestamp: Optional[str]) -> str:
    """Format an ISO-8601 timestamp string into YYYY-MM-DD HH:MM UTC."""
    if not iso_timestamp:
        return "N/A"
    try:
        dt = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return iso_timestamp
