# RepoGraph AI

**Phase 1: Environment Setup and GitHub Repository Retrieval**

RepoGraph AI is a Streamlit-based developer dashboard for inspecting public GitHub repositories, retrieving repository metadata, and exploring filtered directory and file structures via the GitHub REST API.


## Live LInk : https://repograph.streamlit.app/
## Project Structure

```text
RepoGraph-AI/
├── app.py                      # Main Streamlit dashboard application
├── config.py                   # Configuration, environment variables, and filter rules
├── backend/
│   ├── __init__.py
│   └── github_reader.py        # GitHub REST API client, validation, filtering, stats
├── utils/
│   ├── __init__.py
│   └── helpers.py              # URL parsing, formatting, and file classification helpers
├── tests/
│   └── test_github_reader.py   # Pytest unit tests (mocked GitHub API)
├── .streamlit/
│   └── config.toml             # Dark developer theme configuration
├── .env                        # Local environment variables (git-ignored)
├── .env.example                # Example environment configuration
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation

1. Ensure **Python 3.11+** is installed.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

Public repositories work without a GitHub token. To increase the GitHub API rate limit (from 60 to 5,000 requests/hour), copy `.env.example` to `.env` and set `GITHUB_TOKEN`:

```env
GITHUB_TOKEN=your_github_personal_access_token
REQUEST_TIMEOUT=15
```

## Running the Application

```bash
streamlit run app.py
```

## Running Tests

```bash
pytest
```
