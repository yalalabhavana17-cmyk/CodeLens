"""Versioned JSONL dataset utilities for CodeLens GAT experiments.

This module records candidate pairs and their labels. It deliberately does
not infer behavioral ground truth from BFS reachability or execute repository
source code. Labels must be supplied from an observed/curated experiment.
"""

import json
from pathlib import Path


DATASET_SCHEMA_VERSION = "1.0"
IMPACT_LABELS = {0, 1}
RISK_LABELS = {0, 1, 2}
LABEL_SOURCES = {
    "controlled_mutation",
    "test_execution",
    "historical_commit",
    "manual_review",
}
RISK_CLASS_NAMES = {0: "low", 1: "medium", 2: "high"}


def _node_maps(graph, feature_result):
    nodes = {node["id"]: node for node in graph.get("nodes", [])}
    feature_rows = {
        row["node_id"]: row
        for row in feature_result.get("nodes", [])
    }
    return nodes, feature_rows


def validate_example(example):
    """Validate one serialized target/candidate training example.

    A null impact label means unknown and must not be silently converted to 0.
    A known label requires a recognized source and non-empty evidence.
    """
    if not isinstance(example, dict):
        raise ValueError("Each dataset example must be a JSON object.")

    required = {
        "schema_version",
        "repository_id",
        "split_group",
        "experiment_id",
        "target",
        "candidate",
        "impact_label",
        "risk_label",
        "label_source",
        "risk_rubric_version",
        "evidence",
        "baseline",
    }
    missing = sorted(required - set(example))
    if missing:
        raise ValueError(f"Dataset example is missing fields: {', '.join(missing)}")

    if example["schema_version"] != DATASET_SCHEMA_VERSION:
        raise ValueError("Unsupported dataset schema_version.")

    for field in ("repository_id", "split_group"):
        if not isinstance(example[field], str) or not example[field].strip():
            raise ValueError(f"{field} must be a non-empty string.")

    if not isinstance(example["target"], dict) or not example["target"].get("node_id"):
        raise ValueError("target must contain a node_id.")
    if not isinstance(example["candidate"], dict) or not example["candidate"].get("node_id"):
        raise ValueError("candidate must contain a node_id.")
    if example["target"]["node_id"] == example["candidate"]["node_id"]:
        raise ValueError("Target and candidate must be different functions.")

    impact_label = example["impact_label"]
    if impact_label is not None and (
        isinstance(impact_label, bool) or impact_label not in IMPACT_LABELS
    ):
        raise ValueError("impact_label must be 0, 1, or null (unknown).")

    risk_label = example["risk_label"]
    if risk_label is not None and (
        isinstance(risk_label, bool) or risk_label not in RISK_LABELS
    ):
        raise ValueError("risk_label must be 0, 1, 2, or null (unknown).")

    label_source = example["label_source"]
    if label_source is not None and label_source not in LABEL_SOURCES:
        raise ValueError(
            "label_source must be controlled_mutation, test_execution, "
            "historical_commit, manual_review, or null."
        )

    evidence = example["evidence"]
    if not isinstance(evidence, dict):
        raise ValueError("evidence must be a JSON object.")
    if (impact_label is not None or risk_label is not None):
        if label_source is None:
            raise ValueError("Known labels require a label_source.")
        if not evidence:
            raise ValueError("Known labels require supporting evidence.")

    if risk_label is not None:
        rubric = example["risk_rubric_version"]
        if not isinstance(rubric, str) or not rubric.strip():
            raise ValueError("A known risk_label requires risk_rubric_version.")

    baseline = example["baseline"]
    if not isinstance(baseline, dict):
        raise ValueError("baseline must be a JSON object.")
    bfs_value = baseline.get("bfs_reachable")
    if bfs_value is not None and not isinstance(bfs_value, bool):
        raise ValueError("baseline.bfs_reachable must be true, false, or null.")

    for role in ("target", "candidate"):
        values = example[role].get("features")
        if not isinstance(values, list):
            raise ValueError(f"{role}.features must be a numeric list.")
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in values
        ):
            raise ValueError(f"{role}.features must contain only numbers.")

    return True


def _function_snapshot(node, feature_row):
    if feature_row is None:
        raise ValueError(f"Missing feature row for graph node {node['id']}.")
    return {
        "node_id": node["id"],
        "name": node.get("name"),
        "qualified_name": node.get("qualified_name"),
        "file": node.get("file"),
        "line": node.get("line"),
        "features": list(feature_row.get("values", [])),
        "source_available": int(feature_row.get("source_available", 0)),
    }


def build_pair_example(
    repository_id,
    graph,
    feature_result,
    target_node_id,
    candidate_node_id,
    *,
    impact_label=None,
    risk_label=None,
    label_source=None,
    evidence=None,
    experiment_id=None,
    risk_rubric_version=None,
):
    """Build one target/candidate record from graph and feature outputs.

    The candidate can be any function node in the repository, including nodes
    outside the static BFS result. Labels are never inferred here.
    """
    nodes, feature_rows = _node_maps(graph, feature_result)
    if target_node_id not in nodes:
        raise ValueError(f"Unknown target node_id: {target_node_id}")
    if candidate_node_id not in nodes:
        raise ValueError(f"Unknown candidate node_id: {candidate_node_id}")
    if target_node_id == candidate_node_id:
        raise ValueError("Target and candidate must be different functions.")

    target = _function_snapshot(nodes[target_node_id], feature_rows.get(target_node_id))
    candidate = _function_snapshot(
        nodes[candidate_node_id], feature_rows.get(candidate_node_id)
    )

    # This is baseline metadata only. It is not used as the behavioral label.
    bfs_reachable = any(
        edge.get("source") == candidate_node_id
        and edge.get("target") == target_node_id
        for edge in graph.get("reverse_edges", [])
    )

    example = {
        "schema_version": DATASET_SCHEMA_VERSION,
        "repository_id": str(repository_id),
        "split_group": str(repository_id),
        "experiment_id": experiment_id,
        "target": target,
        "candidate": candidate,
        "impact_label": impact_label,
        "risk_label": risk_label,
        "label_source": label_source,
        "risk_rubric_version": risk_rubric_version,
        "evidence": evidence or {},
        "baseline": {
            "bfs_reachable": bfs_reachable,
            "note": "BFS reachability is baseline metadata, not ground truth.",
        },
    }
    validate_example(example)
    return example


def build_unlabeled_candidate_examples(
    repository_id, graph, feature_result, target_node_id, *, experiment_id=None
):
    """Create unknown-label pairs for every other function in the graph.

    This intentionally does not restrict candidates to BFS-reachable nodes.
    """
    nodes = graph.get("nodes", [])
    examples = []
    for node in nodes:
        candidate_id = node["id"]
        if candidate_id == target_node_id:
            continue
        examples.append(build_pair_example(
            repository_id,
            graph,
            feature_result,
            target_node_id,
            candidate_id,
            experiment_id=experiment_id,
        ))
    return examples


def append_examples_jsonl(path, examples):
    """Validate and append examples to a JSON Lines dataset file."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with destination.open("a", encoding="utf-8") as handle:
        for example in examples:
            validate_example(example)
            handle.write(json.dumps(example, ensure_ascii=False) + "\n")
            count += 1
    return count


def load_examples_jsonl(path, *, include_unknown=True):
    """Load and validate a JSONL dataset; optionally omit unknown impact rows."""
    examples = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                example = json.loads(line)
                validate_example(example)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid dataset record at line {line_number}: {exc}"
                ) from exc
            if include_unknown or example["impact_label"] is not None:
                examples.append(example)
    return examples
