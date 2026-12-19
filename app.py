"""RepoGraph AI - Phase 1: Streamlit Dashboard for GitHub Repository Retrieval."""

from collections import defaultdict
from typing import Any

import streamlit as st

from backend.github_reader import (
    GitHubAPIError,
    calculate_repository_statistics,
    filter_repository_files,
    get_repository_metadata,
    get_repository_tree,
    validate_github_url,
)
from config import APP_DESCRIPTION, APP_NAME, APP_SUBTITLE, MAX_DISPLAY_FILES
from utils.helpers import format_bytes, format_iso_date, format_repo_size_kb

st.set_page_config(
    page_title=f"{APP_NAME} - {APP_SUBTITLE}",
    page_icon="🕸️",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _render_header() -> None:
    """Render the application header."""
    st.title(APP_NAME)
    st.caption(f"{APP_SUBTITLE} — {APP_DESCRIPTION}")
    st.divider()


def _analyze_repository(repo_url: str) -> None:
    """Validate URL, fetch metadata and tree from GitHub, and store results in session state."""
    validation = validate_github_url(repo_url)
    if not validation["is_valid"]:
        st.error(validation["error"])
        return

    owner = validation["owner"]
    repo = validation["repo"]

    with st.spinner(f"Retrieving repository data for {owner}/{repo}..."):
        try:
            metadata = get_repository_metadata(owner, repo)
            branch = metadata.get("default_branch")
            if not branch:
                st.warning("This repository has no default branch (it may be empty).")
                st.session_state["analysis_result"] = {
                    "metadata": metadata,
                    "filtered": {"files": [], "directories": [], "excluded_count": 0, "truncated": False},
                    "stats": {"total_files": 0, "total_directories": 0, "excluded_items": 0, "extension_distribution": []},
                }
                return

            tree_data = get_repository_tree(owner, repo, branch)
            filtered = filter_repository_files(tree_data)
            stats = calculate_repository_statistics(filtered)

            st.session_state["analysis_result"] = {
                "metadata": metadata,
                "filtered": filtered,
                "stats": stats,
            }
        except GitHubAPIError as exc:
            st.error(exc.message)


def _render_overview(metadata: dict[str, Any], stats: dict[str, Any]) -> None:
    """Render the Repository Overview metrics section."""
    st.subheader("Repository Overview")
    col1, col2, col3, col4, col5, col6 = st.columns(6)
    col1.metric("Total Files", f"{stats['total_files']:,}")
    col2.metric("Total Directories", f"{stats['total_directories']:,}")
    col3.metric("Primary Language", metadata["language"])
    col4.metric("GitHub Stars", f"{metadata['stars']:,}")
    col5.metric("Forks", f"{metadata['forks']:,}")
    col6.metric("Repository Size", format_repo_size_kb(metadata["size_kb"]))


def _render_repository_info(metadata: dict[str, Any]) -> None:
    """Render the Repository Information section."""
    st.subheader("Repository Information")
    with st.container(border=True):
        info_col1, info_col2 = st.columns(2)
        with info_col1:
            st.markdown(f"**Repository Name:** `{metadata['name']}`")
            st.markdown(f"**Owner:** `{metadata['owner']}`")
            st.markdown(f"**Default Branch:** `{metadata['default_branch'] or 'N/A'}`")
        with info_col2:
            st.markdown(f"**Visibility:** `{metadata['visibility']}`")
            st.markdown(f"**Last Updated:** {format_iso_date(metadata['updated_at'])}")
            st.markdown(f"**Repository Link:** [{metadata['full_name']}]({metadata['html_url']})")

        st.markdown(f"**Description:** {metadata['description']}")


def _render_file_explorer(filtered: dict[str, Any]) -> None:
    """Render the searchable, directory-grouped File Explorer."""
    st.subheader("File Explorer")

    if filtered.get("truncated"):
        st.warning(
            "The GitHub Git Trees API returned a truncated response because this repository is very large. "
            "The file inventory below is incomplete."
        )

    files = filtered.get("files", [])
    if not files:
        st.info("No analyzable files found in this repository.")
        return

    search_col1, search_col2 = st.columns([2, 1])
    with search_col1:
        filename_query = st.text_input(
            "Search by filename or path",
            placeholder="e.g. main.py, utils/, config",
        ).strip().lower()
    with search_col2:
        extensions = sorted({f["extension"] for f in files})
        selected_ext = st.selectbox("Filter by extension", options=["All"] + extensions)

    matching_files = [
        f for f in files
        if (not filename_query or filename_query in f["path"].lower())
        and (selected_ext == "All" or f["extension"] == selected_ext)
    ]

    st.caption(
        f"Showing {len(matching_files):,} of {len(files):,} files "
        f"({filtered.get('excluded_count', 0):,} ignored/sensitive/binary items excluded)"
    )

    if not matching_files:
        st.info("No files match the current filter criteria.")
        return

    displayed_files = matching_files[:MAX_DISPLAY_FILES]
    if len(matching_files) > MAX_DISPLAY_FILES:
        st.info(f"Displaying the first {MAX_DISPLAY_FILES:,} matching files.")

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in displayed_files:
        grouped[f["directory"]].append(f)

    for directory in sorted(grouped.keys()):
        dir_files = grouped[directory]
        label = f"📁 {directory}/ ({len(dir_files)} files)" if directory != "." else f"📁 / (root) ({len(dir_files)} files)"
        with st.expander(label, expanded=(directory == "." or len(grouped) <= 5)):
            for item in sorted(dir_files, key=lambda x: x["name"].lower()):
                size_str = format_bytes(item.get("size"))
                st.text(f"  ├── {item['path']}  ({size_str})")


def _render_extension_summary(stats: dict[str, Any]) -> None:
    """Render the extension-based file distribution summary."""
    st.subheader("File Extension Distribution")
    st.caption(
        "Note: Counts below are grouped by file extension and do not represent "
        "full syntax-based programming language detection."
    )

    dist = stats.get("extension_distribution", [])
    if not dist:
        st.info("No file extensions to summarize.")
        return

    top_dist = dist[:15]
    chart_data = {item["extension"]: item["count"] for item in top_dist}

    col_chart, col_table = st.columns([2, 1])
    with col_chart:
        st.bar_chart(chart_data)
    with col_table:
        st.dataframe(
            dist,
            column_config={
                "extension": "Extension",
                "count": "File Count",
            },
            hide_index=True,
            use_container_width=True,
        )


def main() -> None:
    """Main Streamlit application entry point."""
    _render_header()

    with st.form("repo_input_form"):
        repo_url = st.text_input(
            "GitHub Repository URL",
            placeholder="https://github.com/username/project-name",
            help="Enter the root URL of a public GitHub repository.",
        )
        submitted = st.form_submit_button("Analyze Repository", type="primary")

    if submitted:
        _analyze_repository(repo_url)

    result = st.session_state.get("analysis_result")
    if result:
        st.divider()
        _render_overview(result["metadata"], result["stats"])
        st.divider()
        _render_repository_info(result["metadata"])
        st.divider()
        _render_file_explorer(result["filtered"])
        st.divider()
        _render_extension_summary(result["stats"])


if __name__ == "__main__":
    main()
