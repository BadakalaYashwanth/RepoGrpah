"""Application configuration and environment variable management for RepoGraph AI."""

import os
from dotenv import load_dotenv

load_dotenv()

APP_NAME = "RepoGraph AI"
APP_SUBTITLE = "Intelligent GitHub Repository Analyzer"
APP_DESCRIPTION = (
    "Inspect public GitHub repositories, explore directory structures, "
    "and analyze file distributions using the GitHub REST API."
)

GITHUB_API_BASE_URL = "https://api.github.com"
GITHUB_TOKEN: str = os.getenv("GITHUB_TOKEN", "").strip()

try:
    REQUEST_TIMEOUT: int = int(os.getenv("REQUEST_TIMEOUT", "15"))
except ValueError:
    REQUEST_TIMEOUT = 15

# Safety limits for API processing
MAX_TREE_ITEMS: int = 100_000
MAX_DISPLAY_FILES: int = 5_000
MAX_PYTHON_FILE_SIZE_BYTES: int = 500_000  # 500 KB per Python file
MAX_PYTHON_FILES_TO_ANALYZE: int = 100
MAX_GRAPH_NODES: int = 150
MAX_GRAPH_EDGES: int = 500

# Directories excluded from analysis inventory
IGNORED_DIRECTORIES: frozenset[str] = frozenset({
    ".git",
    "__pycache__",
    "node_modules",
    "venv",
    ".venv",
    "env",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".pytest_cache",
    ".mypy_cache",
    ".tox",
    "coverage",
    "htmlcov",
})

# Sensitive or credential files excluded from analysis inventory
SENSITIVE_FILENAMES: frozenset[str] = frozenset({
    ".env",
    ".env.local",
    ".env.development",
    ".env.production",
    ".env.test",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials.json",
    "secrets.json",
    "service-account.json",
    ".npmrc",
    ".pypirc",
    ".netrc",
})

SENSITIVE_EXTENSIONS: frozenset[str] = frozenset({
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".keystore",
    ".kdbx",
})

# Binary extensions not indexed as source code
BINARY_EXTENSIONS: frozenset[str] = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".svg",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".mkv", ".flv",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a", ".lib",
    ".pyc", ".pyo", ".class", ".jar", ".war",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".sqlite", ".db", ".sqlite3",
})
