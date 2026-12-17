"""Build a GNN-ready function dependency graph from CodeLens static analysis.

This module is deliberately separate from dependency_analyzer.py and
impact_analyzer.py. It transforms their output; it does not alter static
resolution or claim that unresolved calls are confirmed graph edges.
"""

from collections import Counter


def _node_id(file_path, qualified_name, definition_line):
    """Return a stable ID that distinguishes duplicate function names."""
    normalized_path = str(file_path).replace("\\\\", "/")
    return f"{normalized_path}::{qualified_name}::{int(definition_line)}"


def build_function_graph(dependencies):
    """Convert dependency-analyzer output into a directed function graph.

    Nodes represent functions/methods. A resolved call creates:
      * caller --calls--> callee
      * callee --called_by--> caller

    Module-level calls are counted but omitted because this graph's node
    type is intentionally limited to functions and methods. Unresolved
    calls are preserved as metadata, never converted into confirmed edges.

    Returns a JSON-serializable dictionary. Numeric PyG edge_index tensors
    and learned node features are added in later GAT-specific steps.
    """
    definitions = dependencies.get("definitions", {})
    function_calls = dependencies.get("function_calls", [])
    unresolved_calls = dependencies.get("unresolved_calls", [])

    nodes_by_key = {}
    for entries in definitions.values():
        for item in entries:
            if item.get("type") != "function":
                continue

            file_path = item.get("file")
            qualified_name = item.get("qualified_name") or item.get("name")
            line = item.get("line")
            if not file_path or not qualified_name or line is None:
                continue

            node_id = _node_id(file_path, qualified_name, line)
            nodes_by_key[(file_path, int(line))] = {
                "id": node_id,
                "name": item.get("name"),
                "qualified_name": qualified_name,
                "file": file_path,
                "line": int(line),
                "end_line": item.get("end_line"),
                "class_name": item.get("class_name"),
                "parameters": list(item.get("parameters", [])),
                "node_type": "function",
            }

    nodes = sorted(
        nodes_by_key.values(),
        key=lambda node: (node["file"], node["line"], node["qualified_name"]),
    )
    node_index = {node["id"]: index for index, node in enumerate(nodes)}

    call_edges = []
    reverse_edges = []
    module_level_calls = 0
    skipped_unmatched_calls = 0

    for call in function_calls:
        caller = call.get("caller_function")
        if not caller:
            module_level_calls += 1
            continue

        caller_file = call.get("caller_file")
        caller_line = caller.get("line")
        callee_file = call.get("definition_file")
        callee_line = call.get("definition_line")

        caller_node = nodes_by_key.get((caller_file, int(caller_line))) if (
            caller_file and caller_line is not None
        ) else None
        callee_node = nodes_by_key.get((callee_file, int(callee_line))) if (
            callee_file and callee_line is not None
        ) else None

        # Do not guess a node from a name alone: duplicate names are common.
        if caller_node is None or callee_node is None:
            skipped_unmatched_calls += 1
            continue

        evidence = {
            "call_line": call.get("call_line"),
            "called_name": call.get("called_name"),
            "resolution_reason": call.get("resolution_reason"),
            "caller_file": caller_file,
            "callee_file": callee_file,
        }
        call_edges.append({
            "source": caller_node["id"],
            "target": callee_node["id"],
            "edge_type": "calls",
            "evidence": evidence,
        })
        reverse_edges.append({
            "source": callee_node["id"],
            "target": caller_node["id"],
            "edge_type": "called_by",
            "evidence": evidence,
        })

    # Structural counts are useful for later feature extraction and validation.
    outgoing = Counter(edge["source"] for edge in call_edges)
    incoming = Counter(edge["target"] for edge in call_edges)
    for node in nodes:
        node["fan_out"] = outgoing[node["id"]]
        node["fan_in"] = incoming[node["id"]]

    return {
        "nodes": nodes,
        "node_index": node_index,
        "call_edges": call_edges,
        "reverse_edges": reverse_edges,
        "unresolved_calls": unresolved_calls,
        "statistics": {
            "node_count": len(nodes),
            "resolved_call_edge_count": len(call_edges),
            "reverse_edge_count": len(reverse_edges),
            "unresolved_call_count": len(unresolved_calls),
            "module_level_call_count": module_level_calls,
            "skipped_unmatched_call_count": skipped_unmatched_calls,
        },
    }
