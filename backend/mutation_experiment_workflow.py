"""Orchestrate a controlled mutation and prepare a human review packet.

This workflow connects the existing analyzer, graph/feature pipeline, mutation
runner, and attribution-review module. It never auto-labels candidates.
"""

import hashlib
import json
from pathlib import Path

from attribution_review import build_attribution_review
from controlled_mutation_runner import run_controlled_mutation
from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph


def _source_snapshot_hash(file_sources):
    digest = hashlib.sha256()
    for path, source in sorted(file_sources.items()):
        digest.update(str(path).replace("\\", "/").encode("utf-8"))
        digest.update(bytes([0]))
        digest.update(source.encode("utf-8"))
        digest.update(bytes([0]))
    return digest.hexdigest()


def run_reviewable_mutation_experiment(
    repository_root,
    file_sources,
    relative_file,
    old_text,
    new_text,
    *,
    repository_id,
    experiment_id,
    target_node_id,
    test_start_dir="tests",
    pattern="test*.py",
    timeout_seconds=120,
    review_packet_path=None,
):
    """Run baseline/mutant tests and create a pending attribution review.

    file_sources must represent the same repository revision as repository_root.
    The caller explicitly identifies the changed target node; this function
    does not infer a target from a function name.
    """
    if not isinstance(file_sources, dict) or not file_sources:
        raise ValueError("file_sources must be a non-empty path-to-source mapping.")
    if not isinstance(repository_id, str) or not repository_id.strip():
        raise ValueError("repository_id must be a non-empty string.")
    if not isinstance(experiment_id, str) or not experiment_id.strip():
        raise ValueError("experiment_id must be a non-empty string.")

    normalized_file = str(relative_file).replace("\\", "/")
    source_matches = [
        source for path, source in file_sources.items()
        if str(path).replace("\\", "/") == normalized_file
    ]
    if len(source_matches) != 1:
        raise ValueError("relative_file must match exactly one file_sources entry.")
    if (
        not isinstance(source_matches[0], str)
        or not isinstance(old_text, str)
        or not old_text
        or source_matches[0].count(old_text) != 1
    ):
        raise ValueError(
            "old_text must occur exactly once in the supplied baseline source."
        )

    repository_path = Path(repository_root).resolve()
    if not repository_path.is_dir():
        raise ValueError("repository_root must be an existing directory.")
    mutated_source_path = (repository_path / normalized_file).resolve()
    if repository_path not in mutated_source_path.parents:
        raise ValueError("relative_file escapes repository_root.")
    if not mutated_source_path.is_file():
        raise ValueError("Mutation file does not exist in repository_root.")
    actual_source = mutated_source_path.read_text(encoding="utf-8")
    if actual_source != source_matches[0]:
        raise ValueError(
            "file_sources content does not match the repository's baseline file."
        )

    dependencies = analyze_dependencies(file_sources)
    graph = build_function_graph(dependencies)
    feature_result = extract_node_features(graph, file_sources)
    nodes_by_id = {node["id"]: node for node in graph.get("nodes", [])}
    if target_node_id not in nodes_by_id:
        raise ValueError("target_node_id does not exist in the analyzed function graph.")
    target_file = str(nodes_by_id[target_node_id].get("file", "")).replace("\\", "/")
    if target_file != normalized_file:
        raise ValueError(
            "target_node_id must identify a function in the mutated source file."
        )

    source_hash = _source_snapshot_hash(file_sources)
    experiment = run_controlled_mutation(
        repository_root,
        relative_file,
        old_text,
        new_text,
        test_start_dir=test_start_dir,
        pattern=pattern,
        timeout_seconds=timeout_seconds,
    )
    experiment["metadata"] = {
        "repository_id": repository_id,
        "experiment_id": experiment_id,
        "source_snapshot_sha256": source_hash,
        "mutated_file": normalized_file,
        "target_node_id": target_node_id,
        "graph_node_count": len(graph.get("nodes", [])),
        "feature_names": list(feature_result.get("feature_names", [])),
    }

    review_packet = None
    if (
        experiment.get("comparison", {}).get("valid_experiment")
        and experiment.get("comparison", {}).get("outcome")
        == "test_regression_observed"
    ):
        review_packet = build_attribution_review(
            experiment,
            repository_id,
            experiment_id,
            graph,
            target_node_id,
            excluded_file_prefixes=(test_start_dir,),
        )
        review_packet["source_snapshot_sha256"] = source_hash
        review_packet["mutation"] = {
            "file": normalized_file,
            "old_text_sha256": hashlib.sha256(old_text.encode("utf-8")).hexdigest(),
            "new_text_sha256": hashlib.sha256(new_text.encode("utf-8")).hexdigest(),
        }
        if review_packet_path is not None:
            destination = Path(review_packet_path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(
                json.dumps(review_packet, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    return {
        "experiment": experiment,
        "graph": graph,
        "features": feature_result,
        "review_packet": review_packet,
        "review_packet_saved_to": (
            str(review_packet_path)
            if review_packet is not None and review_packet_path is not None
            else None
        ),
    }
