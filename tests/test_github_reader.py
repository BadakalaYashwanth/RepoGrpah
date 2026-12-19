"""Unit tests for RepoGraph AI Phase 1 (URL validation, GitHub API, filtering, statistics)."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from backend.github_reader import (
    GitHubAPIError,
    calculate_repository_statistics,
    filter_repository_files,
    get_repository_metadata,
    get_repository_tree,
    parse_repository_url,
    validate_github_url,
)
from utils.helpers import extract_file_extension


class TestURLValidation:
    """Tests for GitHub URL validation and parsing."""

    def test_valid_github_url(self) -> None:
        result = validate_github_url("https://github.com/octocat/Hello-World")
        assert result["is_valid"] is True
        assert result["owner"] == "octocat"
        assert result["repo"] == "Hello-World"
        assert result["normalized_url"] == "https://github.com/octocat/Hello-World"
        assert result["error"] is None

    def test_valid_github_url_with_trailing_slash_and_git(self) -> None:
        owner, repo = parse_repository_url("https://github.com/pallets/flask.git/")
        assert owner == "pallets"
        assert repo == "flask"

    def test_invalid_domain_url(self) -> None:
        result = validate_github_url("https://gitlab.com/octocat/Hello-World")
        assert result["is_valid"] is False
        assert "github.com" in result["error"]

    def test_malformed_url_missing_scheme(self) -> None:
        result = validate_github_url("github.com/octocat/Hello-World")
        assert result["is_valid"] is False
        assert result["error"] is not None

    def test_url_missing_repository_name(self) -> None:
        result = validate_github_url("https://github.com/octocat")
        assert result["is_valid"] is False
        assert result["error"] is not None

    def test_empty_url(self) -> None:
        result = validate_github_url("   ")
        assert result["is_valid"] is False
        assert result["error"] is not None


class TestGitHubAPIRetrieval:
    """Tests for mocked GitHub REST API metadata and tree retrieval."""

    @patch("backend.github_reader.requests.get")
    def test_get_repository_metadata_success(self, mock_get: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "name": "Hello-World",
            "full_name": "octocat/Hello-World",
            "owner": {"login": "octocat"},
            "description": "My first repository on GitHub!",
            "html_url": "https://github.com/octocat/Hello-World",
            "default_branch": "main",
            "visibility": "public",
            "created_at": "2011-01-26T19:01:12Z",
            "updated_at": "2024-01-01T00:00:00Z",
            "language": "Python",
            "stargazers_count": 100,
            "forks_count": 25,
            "open_issues_count": 3,
            "size": 512,
        }
        mock_get.return_value = mock_response

        meta = get_repository_metadata("octocat", "Hello-World")
        assert meta["name"] == "Hello-World"
        assert meta["owner"] == "octocat"
        assert meta["default_branch"] == "main"
        assert meta["stars"] == 100
        assert meta["forks"] == 25
        assert meta["size_kb"] == 512

    @patch("backend.github_reader.requests.get")
    def test_get_repository_tree_success(self, mock_get: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "sha": "abc123",
            "truncated": False,
            "tree": [
                {"path": "README.md", "type": "blob", "size": 120},
                {"path": "src", "type": "tree"},
                {"path": "src/main.py", "type": "blob", "size": 450},
            ],
        }
        mock_get.return_value = mock_response

        tree = get_repository_tree("octocat", "Hello-World", "main")
        assert tree["branch"] == "main"
        assert tree["truncated"] is False
        assert len(tree["tree"]) == 3

    @patch("backend.github_reader.requests.get")
    def test_api_404_error_handling(self, mock_get: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_get.return_value = mock_response

        with pytest.raises(GitHubAPIError) as exc_info:
            get_repository_metadata("octocat", "nonexistent-repo")
        assert exc_info.value.status_code == 404

    @patch("backend.github_reader.requests.get")
    def test_api_rate_limit_error_handling(self, mock_get: MagicMock) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 403
        mock_response.headers = {"X-RateLimit-Remaining": "0"}
        mock_get.return_value = mock_response

        with pytest.raises(GitHubAPIError) as exc_info:
            get_repository_metadata("octocat", "Hello-World")
        assert "rate limit" in exc_info.value.message.lower()

    @patch("backend.github_reader.requests.get")
    def test_api_timeout_error_handling(self, mock_get: MagicMock) -> None:
        mock_get.side_effect = requests.Timeout("timed out")

        with pytest.raises(GitHubAPIError) as exc_info:
            get_repository_metadata("octocat", "Hello-World")
        assert "timed out" in exc_info.value.message.lower()


class TestFilteringAndStatistics:
    """Tests for file filtering, extension identification, and empty repo handling."""

    def test_filter_repository_files_excludes_ignored_and_sensitive(self) -> None:
        tree_data = {
            "truncated": False,
            "tree": [
                {"path": ".git/config", "type": "blob", "size": 100},
                {"path": "node_modules/pkg/index.js", "type": "blob", "size": 200},
                {"path": "__pycache__/app.cpython-311.pyc", "type": "blob", "size": 300},
                {"path": ".env", "type": "blob", "size": 50},
                {"path": "keys/private.pem", "type": "blob", "size": 1024},
                {"path": "assets/logo.png", "type": "blob", "size": 4096},
                {"path": "src", "type": "tree"},
                {"path": "src/app.py", "type": "blob", "size": 800},
                {"path": "README.md", "type": "blob", "size": 500},
            ],
        }

        filtered = filter_repository_files(tree_data)
        paths = [f["path"] for f in filtered["files"]]
        assert paths == ["src/app.py", "README.md"]
        assert len(filtered["directories"]) == 1
        assert filtered["excluded_count"] == 6

    def test_extension_identification(self) -> None:
        assert extract_file_extension("src/main.py") == ".py"
        assert extract_file_extension("README.MD") == ".md"
        assert extract_file_extension("Makefile") == "(no extension)"

    def test_empty_repository_handling(self) -> None:
        filtered = filter_repository_files({"truncated": False, "tree": []})
        stats = calculate_repository_statistics(filtered)
        assert stats["total_files"] == 0
        assert stats["total_directories"] == 0
        assert stats["extension_distribution"] == []
