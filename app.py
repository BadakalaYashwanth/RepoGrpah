"""RepoGraph AI - Phase 1: Streamlit Dashboard for GitHub Repository Retrieval."""

from collections import defaultdict
from typing import Any

import streamlit as st

from backend.code_analyzer import analyze_repository
from backend.file_processor import identify_python_files, retrieve_python_sources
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
                st.session_state.pop("python_analysis", None)
                st.session_state["analysis_result"] = {
                    "metadata": metadata,
                    "filtered": {"files": [], "directories": [], "excluded_count": 0, "truncated": False},
                    "stats": {"total_files": 0, "total_directories": 0, "excluded_items": 0, "extension_distribution": []},
                }
                return

            tree_data = get_repository_tree(owner, repo, branch)
            filtered = filter_repository_files(tree_data)
            stats = calculate_repository_statistics(filtered)

            st.session_state.pop("python_analysis", None)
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


def _run_python_analysis(result: dict[str, Any]) -> None:
    """Retrieve Python source files and run AST analysis."""
    metadata = result["metadata"]
    owner = metadata["owner"]
    repo = metadata["name"]
    branch = metadata.get("default_branch")
    files = result["filtered"].get("files", [])

    if not branch:
        st.warning("Cannot analyze Python code: repository has no default branch.")
        return

    with st.spinner("Retrieving Python source files and running AST analysis..."):
        retrieval = retrieve_python_sources(owner, repo, branch, files)
        analysis = analyze_repository(retrieval["python_files"])
        st.session_state["python_analysis"] = {
            "retrieval": retrieval,
            "analysis": analysis,
        }


def _render_source_slice(source_map: dict[str, str], file_path: str, line_start: int, line_end: int) -> None:
    """Display a line-range slice of source code."""
    source = source_map.get(file_path)
    if not source:
        st.info("Source code not available for this item.")
        return
    lines = source.splitlines()
    start_idx = max(0, line_start - 1)
    end_idx = min(len(lines), line_end)
    snippet = "\n".join(lines[start_idx:end_idx])
    st.caption(f"{file_path} (lines {line_start}–{line_end})")
    st.code(snippet, language="python", line_numbers=True)


def _render_python_analysis_section(result: dict[str, Any]) -> None:
    """Render Phase 2: Python Code Analysis section."""
    st.subheader("Python Code Analysis")
    discovered_py = identify_python_files(result["filtered"].get("files", []))
    st.caption(f"Discovered {len(discovered_py):,} Python (.py) files in the filtered repository inventory.")

    if not discovered_py:
        st.info("No Python (.py) files found in this repository.")
        return

    if st.button("Analyze Python Code", type="primary"):
        _run_python_analysis(result)

    py_state = st.session_state.get("python_analysis")
    if not py_state:
        return

    retrieval = py_state["retrieval"]
    analysis = py_state["analysis"]
    stats = analysis["statistics"]

    if retrieval["skipped_files"] or retrieval["failed_files"]:
        st.warning(
            f"Skipped {len(retrieval['skipped_files'])} file(s) due to limits and "
            f"failed to retrieve {len(retrieval['failed_files'])} file(s)."
        )

    # A. Analysis Summary
    st.markdown("#### Analysis Summary")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Python Files", f"{retrieval['total_discovered']:,}")
    c2.metric("Analyzed", f"{stats['successful_files']:,}")
    c3.metric("Functions", f"{stats['total_functions']:,}")
    c4.metric("Classes", f"{stats['total_classes']:,}")
    c5.metric("Imports", f"{stats['total_imports']:,}")
    c6.metric("Methods", f"{stats['total_methods']:,}")

    tab_file, tab_func, tab_class, tab_import, tab_source = st.tabs([
        "File Analysis Explorer",
        "Function Explorer",
        "Class Explorer",
        "Import Explorer",
        "Source Code Viewer",
    ])

    # B. File Analysis Explorer
    with tab_file:
        file_results = analysis["file_results"]
        if not file_results:
            st.info("No analyzed files available.")
        else:
            file_paths = [f["file_path"] for f in file_results]
            selected_path = st.selectbox("Select a Python file", options=file_paths)
            selected_file = next(f for f in file_results if f["file_path"] == selected_path)

            st.markdown(f"**File:** `{selected_file['file_path']}` | **Status:** `{selected_file['status']}`")
            if selected_file["error"]:
                st.error(selected_file["error"])
            if selected_file["module_docstring"]:
                st.markdown(f"**Module Docstring:** {selected_file['module_docstring']}")

            col_a, col_b = st.columns(2)
            with col_a:
                st.markdown("**Imports**")
                st.dataframe(selected_file["imports"], hide_index=True, use_container_width=True)
                st.markdown("**Functions**")
                st.dataframe(selected_file["functions"], hide_index=True, use_container_width=True)
            with col_b:
                st.markdown("**Classes**")
                st.dataframe(
                    [{k: v for k, v in c.items() if k != "methods"} for c in selected_file["classes"]],
                    hide_index=True,
                    use_container_width=True,
                )
                st.markdown("**Methods**")
                st.dataframe(selected_file["methods"], hide_index=True, use_container_width=True)

            st.markdown("**Function Calls**")
            st.dataframe(selected_file["function_calls"], hide_index=True, use_container_width=True)
            if selected_file["inheritance"]:
                st.markdown("**Inheritance**")
                st.dataframe(selected_file["inheritance"], hide_index=True, use_container_width=True)

    # C. Function Explorer
    with tab_func:
        all_funcs = analysis["all_functions"]
        query = st.text_input("Search functions by name or file", key="func_search").strip().lower()
        filtered_funcs = [
            f for f in all_funcs
            if not query or query in f["name"].lower() or query in f["file_path"].lower()
        ]
        if filtered_funcs:
            st.dataframe(
                [
                    {
                        "Function": f["name"],
                        "File": f["file_path"],
                        "Parameters": ", ".join(f["parameters"]),
                        "Line": f["line_start"],
                        "Async": f["is_async"],
                        "Docstring": f["docstring"] or "",
                    }
                    for f in filtered_funcs
                ],
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.info("No matching functions found.")

    # D. Class Explorer
    with tab_class:
        all_classes = analysis["all_classes"]
        if all_classes:
            st.dataframe(
                [
                    {
                        "Class": c["name"],
                        "File": c["file_path"],
                        "Base Classes": ", ".join(c["base_classes"]),
                        "Methods": ", ".join(m["name"] for m in c["methods"]),
                        "Line": c["line_start"],
                    }
                    for c in all_classes
                ],
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.info("No classes found.")

    # E. Import Explorer
    with tab_import:
        all_imports = analysis["all_imports"]
        if all_imports:
            st.dataframe(
                [
                    {
                        "Module": imp["module"],
                        "Names": ", ".join(imp["names"]),
                        "File": imp["file_path"],
                        "Line": imp["line"],
                    }
                    for imp in all_imports
                ],
                hide_index=True,
                use_container_width=True,
            )
        else:
            st.info("No imports found.")

    # F. Source Code Viewer
    with tab_source:
        source_items: list[dict[str, Any]] = []
        for f in analysis["all_functions"]:
            source_items.append({
                "label": f"def {f['name']} ({f['file_path']}:{f['line_start']})",
                "file_path": f["file_path"],
                "line_start": f["line_start"],
                "line_end": f["line_end"],
            })
        for c in analysis["all_classes"]:
            source_items.append({
                "label": f"class {c['name']} ({c['file_path']}:{c['line_start']})",
                "file_path": c["file_path"],
                "line_start": c["line_start"],
                "line_end": c["line_end"],
            })

        if source_items:
            selected_label = st.selectbox("Select a function or class to view source", [i["label"] for i in source_items])
            chosen = next(i for i in source_items if i["label"] == selected_label)
            _render_source_slice(analysis["source_map"], chosen["file_path"], chosen["line_start"], chosen["line_end"])
        else:
            st.info("No functions or classes available to inspect.")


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
        st.divider()
        _render_python_analysis_section(result)


if __name__ == "__main__":
    main()
