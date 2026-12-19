"""NetworkX dependency graph builder and statistics calculator for Phase 3."""

import posixpath
from typing import Any

import networkx as nx


def _classify_node_type(file_path: str) -> str:
    """Categorize a Python file for visual grouping."""
    name = posixpath.basename(file_path).lower()
    if name in ("app.py", "main.py", "run.py", "manage.py", "wsgi.py", "asgi.py"):
        return "entrypoint"
    if "config" in name or name == "settings.py":
        return "config"
    if "util" in file_path.lower() or "helper" in name:
        return "utility"
    return "python"


def build_dependency_graph(
    repository_analysis: dict[str, Any],
    dependencies_data: dict[str, Any],
) -> nx.MultiDiGraph:
    """Build a directed MultiDiGraph where edges represent Source -> Target dependencies.

    Convention: A -> B means file A depends on file B (imports, calls, or inherits from B).
    """
    graph = nx.MultiDiGraph()
    file_results = repository_analysis.get("file_results", [])

    for fr in file_results:
        file_path = fr.get("file_path", "")
        if not file_path:
            continue
        stats = fr.get("statistics", {})
        graph.add_node(
            file_path,
            node_id=file_path,
            file_path=file_path,
            file_name=posixpath.basename(file_path),
            extension=".py",
            language=fr.get("language", "Python"),
            num_functions=stats.get("total_functions", 0),
            num_classes=stats.get("total_classes", 0),
            num_imports=stats.get("total_imports", 0),
            node_type=_classify_node_type(file_path),
        )

    for dep in dependencies_data.get("dependencies", []):
        src = dep.get("source_id")
        tgt = dep.get("target_id")
        if not src or not tgt:
            continue
        if src not in graph or tgt not in graph:
            continue

        graph.add_edge(
            src,
            tgt,
            relationship_type=dep.get("relationship_type", "references"),
            evidence=dep.get("evidence", ""),
            source_line=dep.get("source_line", 0),
            resolution_status=dep.get("resolution_status", "resolved"),
        )

    return graph


def calculate_graph_statistics(
    graph: nx.MultiDiGraph,
    dependencies_data: dict[str, Any],
) -> dict[str, Any]:
    """Calculate directed and undirected graph metrics."""
    total_nodes = graph.number_of_nodes()
    total_edges = graph.number_of_edges()

    rel_counts = {"imports": 0, "calls": 0, "inherits": 0, "references": 0}
    for _, _, data in graph.edges(data=True):
        rtype = data.get("relationship_type", "references")
        if rtype in rel_counts:
            rel_counts[rtype] += 1

    isolated_nodes = sorted(nx.isolates(graph))

    in_degrees = sorted(
        ((node, deg) for node, deg in graph.in_degree() if deg > 0),
        key=lambda x: x[1],
        reverse=True,
    )
    out_degrees = sorted(
        ((node, deg) for node, deg in graph.out_degree() if deg > 0),
        key=lambda x: x[1],
        reverse=True,
    )

    unresolved_count = len(dependencies_data.get("unresolved_imports", [])) + len(
        dependencies_data.get("unresolved_calls", [])
    )

    weakly_cc = nx.number_weakly_connected_components(graph) if total_nodes > 0 else 0
    strongly_cc = nx.number_strongly_connected_components(graph) if total_nodes > 0 else 0

    return {
        "total_nodes": total_nodes,
        "total_edges": total_edges,
        "import_dependencies": rel_counts["imports"],
        "function_calls": rel_counts["calls"],
        "inheritance_relationships": rel_counts["inherits"],
        "other_references": rel_counts["references"],
        "unresolved_relationships": unresolved_count,
        "isolated_nodes": isolated_nodes,
        "isolated_count": len(isolated_nodes),
        "top_incoming": [{"file": n, "count": d} for n, d in in_degrees[:10]],
        "top_outgoing": [{"file": n, "count": d} for n, d in out_degrees[:10]],
        "weakly_connected_components": weakly_cc,
        "strongly_connected_components": strongly_cc,
    }
