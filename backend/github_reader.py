"""GitHub REST API integration, repository validation, and file-tree analysis."""

import posixpath
from collections import Counter
from typing import Any, Optional

import requests

from config import GITHUB_API_BASE_URL, GITHUB_TOKEN, MAX_TREE_ITEMS, REQUEST_TIMEOUT
from utils.helpers import (
    extract_file_extension,
    is_binary_file,
    is_ignored_directory_path,
    is_sensitive_file,
    parse_github_url_parts,
)


class GitHubAPIError(Exception):
    """Raised when a GitHub API request fails or returns an error status."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _build_headers() -> dict[str, str]:
    """Build HTTP headers for GitHub REST API requests."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "RepoGraph-AI/1.0",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def _github_get(url: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Perform a GET request against the GitHub REST API with error handling."""
    try:
        response = requests.get(
            url,
            headers=_build_headers(),
            params=params,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.Timeout as exc:
        raise GitHubAPIError(
            f"Request to GitHub timed out after {REQUEST_TIMEOUT} seconds."
        ) from exc
    except requests.ConnectionError as exc:
        raise GitHubAPIError(
            "Unable to connect to GitHub. Check your network connection."
        ) from exc
    except requests.RequestException as exc:
        raise GitHubAPIError(f"Network error while contacting GitHub: {exc}") from exc

    if response.status_code == 200:
        try:
            return response.json()
        except ValueError as exc:
            raise GitHubAPIError("Received invalid JSON response from GitHub.", 200) from exc

    if response.status_code == 404:
        raise GitHubAPIError(
            "Repository not found. It may not exist or may be private.",
            status_code=404,
        )
    if response.status_code == 403:
        remaining = response.headers.get("X-RateLimit-Remaining")
        if remaining == "0":
            raise GitHubAPIError(
                "GitHub API rate limit exceeded. Configure a GITHUB_TOKEN in .env to increase limits.",
                status_code=403,
            )
        raise GitHubAPIError(
            "Access forbidden by GitHub API. The repository may be private or restricted.",
            status_code=403,
        )
    if response.status_code == 401:
        raise GitHubAPIError(
            "GitHub API authentication failed. Check your GITHUB_TOKEN configuration.",
            status_code=401,
        )
    if response.status_code == 409:
        raise GitHubAPIError(
            "Repository is empty (no commits or default branch).",
            status_code=409,
        )

    raise GitHubAPIError(
        f"GitHub API returned unexpected status {response.status_code}.",
        status_code=response.status_code,
    )


def validate_github_url(repo_url: str) -> dict[str, Any]:
    """Validate a GitHub repository URL and return structured validation info.

    Does not verify that the repository exists on GitHub.
    """
    owner, repo, error = parse_github_url_parts(repo_url)
    if error:
        return {
            "is_valid": False,
            "owner": None,
            "repo": None,
            "normalized_url": None,
            "error": error,
        }

    return {
        "is_valid": True,
        "owner": owner,
        "repo": repo,
        "normalized_url": f"https://github.com/{owner}/{repo}",
        "error": None,
    }


def parse_repository_url(repo_url: str) -> tuple[str, str]:
    """Extract (owner, repo) from a GitHub URL or raise ValueError if invalid."""
    validation = validate_github_url(repo_url)
    if not validation["is_valid"]:
        raise ValueError(validation["error"])
    return validation["owner"], validation["repo"]


def get_repository_metadata(owner: str, repo: str) -> dict[str, Any]:
    """Retrieve repository metadata from the GitHub REST API."""
    url = f"{GITHUB_API_BASE_URL}/repos/{owner}/{repo}"
    data = _github_get(url)

    owner_info = data.get("owner") or {}
    return {
        "name": data.get("name", repo),
        "full_name": data.get("full_name", f"{owner}/{repo}"),
        "owner": owner_info.get("login", owner),
        "description": data.get("description") or "No description provided.",
        "html_url": data.get("html_url", f"https://github.com/{owner}/{repo}"),
        "default_branch": data.get("default_branch"),
        "visibility": data.get("visibility", "private" if data.get("private") else "public"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "language": data.get("language") or "Not specified",
        "stars": data.get("stargazers_count", 0),
        "forks": data.get("forks_count", 0),
        "open_issues": data.get("open_issues_count", 0),
        "size_kb": data.get("size", 0),
    }


def get_default_branch(owner: str, repo: str) -> str:
    """Retrieve the default branch name for a repository."""
    metadata = get_repository_metadata(owner, repo)
    branch = metadata.get("default_branch")
    if not branch:
        raise GitHubAPIError("Repository does not have a default branch.")
    return branch


def get_repository_tree(owner: str, repo: str, branch: str) -> dict[str, Any]:
    """Retrieve the recursive Git tree for a repository branch."""
    if not branch:
        raise GitHubAPIError("A branch name is required to retrieve the repository tree.")

    url = f"{GITHUB_API_BASE_URL}/repos/{owner}/{repo}/git/trees/{branch}"
    data = _github_get(url, params={"recursive": "1"})

    raw_tree = data.get("tree", [])
    truncated = bool(data.get("truncated", False))

    if len(raw_tree) > MAX_TREE_ITEMS:
        raw_tree = raw_tree[:MAX_TREE_ITEMS]
        truncated = True

    return {
        "sha": data.get("sha"),
        "branch": branch,
        "truncated": truncated,
        "tree": raw_tree,
    }


def filter_repository_files(tree_data: dict[str, Any]) -> dict[str, Any]:
    """Filter out ignored directories, sensitive files, and binary files from tree data."""
    raw_items = tree_data.get("tree", [])

    files: list[dict[str, Any]] = []
    directories: list[dict[str, Any]] = []
    excluded_count = 0

    for item in raw_items:
        path = item.get("path", "")
        item_type = item.get("type", "")
        if not path:
            continue

        if is_ignored_directory_path(path):
            excluded_count += 1
            continue

        if item_type == "tree":
            directories.append({"path": path, "type": "tree"})
        elif item_type == "blob":
            if is_sensitive_file(path) or is_binary_file(path):
                excluded_count += 1
                continue

            files.append({
                "path": path,
                "name": posixpath.basename(path),
                "directory": posixpath.dirname(path) or ".",
                "extension": extract_file_extension(path),
                "type": "blob",
                "size": item.get("size"),
            })

    return {
        "files": files,
        "directories": directories,
        "excluded_count": excluded_count,
        "truncated": bool(tree_data.get("truncated", False)),
    }


def calculate_repository_statistics(filtered_data: dict[str, Any]) -> dict[str, Any]:
    """Calculate file, directory, and extension-distribution statistics."""
    files = filtered_data.get("files", [])
    directories = filtered_data.get("directories", [])

    ext_counts = Counter(f["extension"] for f in files)
    extension_distribution = [
        {"extension": ext, "count": count}
        for ext, count in ext_counts.most_common()
    ]

    return {
        "total_files": len(files),
        "total_directories": len(directories),
        "excluded_items": filtered_data.get("excluded_count", 0),
        "extension_distribution": extension_distribution,
    }
