"""Convert CodeLens graph/features into deterministic GAT input tensors.

The pure-Python adapter has no ML dependencies, which keeps static analysis
usable without PyTorch. PyTorch Geometric conversion is an optional helper.
"""

EDGE_TYPE_TO_ID = {
    "calls": 0,
    "called_by": 1,
}


def build_gat_inputs(graph, feature_result):
    """Create index-aligned node features and directed edge arrays.

    Returns plain Python lists so this stage can be tested without installing
    PyTorch/PyTorch Geometric. Each resolved call contributes both directions.
    """
    nodes = graph.get("nodes", [])
    node_index = graph.get("node_index", {})
    feature_rows = feature_result.get("nodes", [])
    feature_by_id = {
        row["node_id"]: row
        for row in feature_rows
    }

    expected_ids = [node["id"] for node in nodes]
    if len(node_index) != len(nodes):
        raise ValueError("Graph node_index does not match graph nodes.")
    for position, node_id in enumerate(expected_ids):
        if node_index.get(node_id) != position:
            raise ValueError("Graph node_index must match the nodes list order.")
    missing = [node_id for node_id in expected_ids if node_id not in feature_by_id]
    if missing:
        raise ValueError(
            f"Missing feature rows for {len(missing)} graph node(s)."
        )

    feature_names = list(feature_result.get("feature_names", []))
    x = []
    source_mask = []
    for node_id in expected_ids:
        row = feature_by_id[node_id]
        values = row.get("values", [])
        if len(values) != len(feature_names):
            raise ValueError(
                f"Feature width mismatch for node {node_id}: "
                f"expected {len(feature_names)}, got {len(values)}."
            )
        x.append([float(value) for value in values])
        source_mask.append(int(row.get("source_available", 0)))

    edge_index = [[], []]
    edge_type = []
    edge_evidence = []
    for edge_group in ("call_edges", "reverse_edges"):
        for edge in graph.get(edge_group, []):
            source_id = edge["source"]
            target_id = edge["target"]
            if source_id not in node_index or target_id not in node_index:
                raise ValueError("Graph edge references an unknown node.")
            edge_index[0].append(node_index[source_id])
            edge_index[1].append(node_index[target_id])
            edge_type.append(EDGE_TYPE_TO_ID[edge["edge_type"]])
            edge_evidence.append(edge.get("evidence"))

    return {
        "node_ids": expected_ids,
        "feature_names": feature_names,
        "x": x,
        "edge_index": edge_index,
        "edge_type": edge_type,
        "source_mask": source_mask,
        "edge_evidence": edge_evidence,
        "statistics": {
            "node_count": len(expected_ids),
            "feature_count": len(feature_names),
            "directed_edge_count": len(edge_type),
            "calls_edge_count": edge_type.count(EDGE_TYPE_TO_ID["calls"]),
            "called_by_edge_count": edge_type.count(EDGE_TYPE_TO_ID["called_by"]),
            "nodes_without_source": source_mask.count(0),
        },
    }


def to_pyg_data(gat_inputs):
    """Convert plain inputs into torch_geometric.data.Data on demand.

    Install a PyTorch build compatible with the machine first, then install
    the matching PyG package. Importing this module itself needs neither.
    """
    try:
        import torch
        from torch_geometric.data import Data
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch and PyTorch Geometric are required for tensor conversion. "
            "Install versions compatible with your Python and hardware."
        ) from exc

    x = torch.tensor(gat_inputs["x"], dtype=torch.float)
    if gat_inputs["edge_index"][0]:
        edge_index = torch.tensor(
            gat_inputs["edge_index"], dtype=torch.long
        )
    else:
        edge_index = torch.empty((2, 0), dtype=torch.long)

    edge_type = torch.tensor(gat_inputs["edge_type"], dtype=torch.long)
    source_mask = torch.tensor(gat_inputs["source_mask"], dtype=torch.bool)

    data = Data(x=x, edge_index=edge_index)
    data.edge_type = edge_type
    data.source_mask = source_mask
    data.node_ids = gat_inputs["node_ids"]
    data.feature_names = gat_inputs["feature_names"]
    return data
