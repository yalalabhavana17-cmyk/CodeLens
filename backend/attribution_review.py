"""Human-reviewed attribution for controlled mutation experiments.

Execution coverage is evidence for review, never an automatic candidate label.
Only explicit reviewer decisions are converted into labeled dataset examples.
"""

from copy import deepcopy

from impact_dataset import build_pair_example, validate_example


REVIEW_SCHEMA_VERSION = "1.0"


def _node_lookup(graph):
    return {node["id"]: node for node in graph.get("nodes", [])}


def _coverage_node_ids(function_ids, graph_nodes):
    """Map runtime tracer IDs to AST graph IDs without name-based guessing.

    Python's runtime qualname inserts the locals marker between a function
    and nested functions. The AST graph omits that runtime marker, so normalize
    only it while preserving the file path and definition line.
    """
    known = set(graph_nodes)
    matched = set()
    for function_id in function_ids:
        parts = str(function_id).rsplit("::", 2)
        if len(parts) != 3:
            continue
        file_path, qualified_name, line = parts
        normalized_name = qualified_name.replace(".<locals>.", ".")
        normalized_id = f"{file_path}::{normalized_name}::{line}"
        if normalized_id in known:
            matched.add(normalized_id)
    return sorted(matched)


def _is_excluded_file(file_path, excluded_file_prefixes):
    normalized = str(file_path or "").replace("\\", "/").strip("/")
    for prefix in excluded_file_prefixes:
        normalized_prefix = str(prefix).replace("\\", "/").strip("/")
        if normalized_prefix and (
            normalized == normalized_prefix
            or normalized.startswith(normalized_prefix + "/")
        ):
            return True
    return False


def _static_bfs_caller_ids(graph, target_node_id):
    """Return all direct and transitive callers reachable from the target."""
    reverse_edges = graph.get("reverse_edges", [])
    reachable = set()
    pending = [target_node_id]

    while pending:
        current_id = pending.pop(0)
        for edge in reverse_edges:
            if edge.get("source") != current_id:
                continue
            caller_id = edge.get("target")
            if caller_id and caller_id not in reachable:
                reachable.add(caller_id)
                pending.append(caller_id)

    return reachable


def build_attribution_review(
    experiment_result,
    repository_id,
    experiment_id,
    graph,
    target_node_id,
    *,
    excluded_file_prefixes=(),
):
    """Build a pending review packet for non-target, non-excluded functions.

    Candidates outside BFS are retained. Test files can be excluded from the
    prediction candidate pool while their execution still traces production
    functions. Coverage flags indicate execution, not causality.
    """
    comparison = experiment_result.get("comparison", {})
    baseline = experiment_result.get("baseline", {})
    mutant = experiment_result.get("mutant", {})
    if not comparison.get("valid_experiment"):
        raise ValueError("Cannot review an invalid or incomplete experiment.")
    if comparison.get("outcome") != "test_regression_observed":
        raise ValueError("Attribution review requires an observed mutant regression.")
    if baseline.get("status") != "completed" or mutant.get("status") != "completed":
        raise ValueError("Both baseline and mutant test runs must be completed.")

    nodes = _node_lookup(graph)
    if target_node_id not in nodes:
        raise ValueError(f"Unknown target node_id: {target_node_id}")

    coverage = experiment_result.get("function_coverage_comparison", {})
    raw_executed = coverage.get("functions_executed_by_newly_failing_tests", [])
    executed_ids = set(_coverage_node_ids(raw_executed, nodes))
    newly_failing_tests = list(comparison.get("newly_failing_tests", []))
    if not newly_failing_tests:
        raise ValueError("Regression outcome has no newly failing test identifiers.")

    excluded_prefixes = tuple(excluded_file_prefixes or ())
    static_bfs_callers = _static_bfs_caller_ids(graph, target_node_id)
    candidates = []
    for node_id, node in sorted(nodes.items()):
        if node_id == target_node_id:
            continue
        if _is_excluded_file(node.get("file"), excluded_prefixes):
            continue
        candidates.append({
            "candidate_node_id": node_id,
            "candidate": {
                "file": node.get("file"),
                "qualified_name": node.get("qualified_name"),
                "line": node.get("line"),
            },
            "executed_by_newly_failing_test": node_id in executed_ids,
            "static_bfs_reachable": node_id in static_bfs_callers,
            "review_status": "pending",
            "impact_label": None,
            "reviewer": None,
            "rationale": None,
            "evidence": {},
        })

    return {
        "review_schema_version": REVIEW_SCHEMA_VERSION,
        "repository_id": str(repository_id),
        "experiment_id": str(experiment_id),
        "target_node_id": target_node_id,
        "target_executed_by_newly_failing_test": target_node_id in executed_ids,
        "excluded_candidate_file_prefixes": list(excluded_prefixes),
        "experiment_outcome": comparison["outcome"],
        "newly_failing_tests": newly_failing_tests,
        "coverage_note": (
            "Execution is not causality. A function visited by a failing test "
            "must not be labeled positive without reviewer attribution. "
            "Unexecuted candidates remain unknown, not negative. The changed "
            "target's execution is reported separately; test-file functions "
            "are excluded from the prediction candidate pool."
        ),
        "candidates": candidates,
    }


def adjudicate_candidate(
    review_packet,
    graph,
    feature_result,
    candidate_node_id,
    *,
    impact_label,
    reviewer,
    rationale,
    evidence,
    negative_observation_protocol=None,
):
    """Apply one explicit human decision and return a dataset-ready pair.

    A negative label requires a documented observation protocol. Merely not
    appearing in execution coverage is never sufficient for impact_label=0.
    """
    if impact_label not in (0, 1) or isinstance(impact_label, bool):
        raise ValueError("impact_label must be 0 or 1.")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("A non-empty reviewer identifier is required.")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("A non-empty reviewer rationale is required.")
    if not isinstance(evidence, dict) or not evidence:
        raise ValueError("Reviewer evidence must be a non-empty object.")
    if impact_label == 0 and (
        not isinstance(negative_observation_protocol, str)
        or not negative_observation_protocol.strip()
    ):
        raise ValueError(
            "A negative label requires a documented negative_observation_protocol."
        )

    candidates = {
        item["candidate_node_id"]: item
        for item in review_packet.get("candidates", [])
    }
    if candidate_node_id not in candidates:
        raise ValueError("Candidate is not present in this review packet.")
    item = candidates[candidate_node_id]
    if item["review_status"] != "pending":
        raise ValueError("Candidate has already been adjudicated.")

    review_evidence = deepcopy(evidence)
    review_evidence.update({
        "experiment_id": review_packet["experiment_id"],
        "newly_failing_tests": list(review_packet["newly_failing_tests"]),
        "executed_by_newly_failing_test": item["executed_by_newly_failing_test"],
        "static_bfs_reachable": item["static_bfs_reachable"],
        "reviewer_rationale": rationale.strip(),
    })
    if negative_observation_protocol:
        review_evidence["negative_observation_protocol"] = (
            negative_observation_protocol.strip()
        )

    example = build_pair_example(
        review_packet["repository_id"],
        graph,
        feature_result,
        review_packet["target_node_id"],
        candidate_node_id,
        impact_label=impact_label,
        label_source="manual_review",
        evidence=review_evidence,
        experiment_id=review_packet["experiment_id"],
    )
    validate_example(example)

    item.update({
        "review_status": "adjudicated",
        "impact_label": impact_label,
        "reviewer": reviewer.strip(),
        "rationale": rationale.strip(),
        "evidence": review_evidence,
    })
    return example
