"""Manually adjudicate the approved caller in reproduced Mutation-002 v2.

The exact experiment source snapshot is reconstructed using the v2 runner's
collector, excluding only this post-experiment reviewer. The packet hash,
target, candidate, execution, BFS status, and regression are validated before
any dataset or packet write.
"""

import hashlib
import json
from pathlib import Path

from attribution_review import adjudicate_candidate
from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph
from impact_dataset import append_examples_jsonl, load_examples_jsonl


ROOT = Path(__file__).resolve().parent
PACKET_PATH = (
    ROOT / "data" / "review_packets" / "mutation-002-reproduced-v2.json"
)
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

EXPERIMENT_ID = "mutation-002-reproduced-v2"
TARGET_NODE_ID = (
    "dependency_analyzer.py::"
    "analyze_dependencies.matching_module_files::104"
)
CANDIDATE_NODE_ID = "dependency_analyzer.py::analyze_dependencies::6"
FAILING_TEST = (
    "tests.test_module_import_resolution."
    "TestModuleImportResolution."
    "test_from_import_resolves_to_the_imported_module_when_names_are_duplicated"
)
REVIEWER_ID = "user-approved"

EXCLUDED_DIRECTORIES = {
    ".git", ".venv", "venv", "__pycache__", "node_modules",
    "build", "dist", ".pytest_cache",
}


def source_snapshot_hash(file_sources):
    digest = hashlib.sha256()
    for path, source in sorted(file_sources.items()):
        digest.update(str(path).replace("\\", "/").encode("utf-8"))
        digest.update(bytes([0]))
        digest.update(source.encode("utf-8"))
        digest.update(bytes([0]))
    return digest.hexdigest()


def collect_verified_sources():
    """Recreate reproduce_mutation_002_v2.py's exact collector."""
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        if path.name == "review_reproduced_mutation_002_v2.py":
            continue
        sources[path.relative_to(ROOT).as_posix()] = path.read_text(
            encoding="utf-8"
        )
    return sources


def main():
    if not PACKET_PATH.is_file():
        raise FileNotFoundError(f"Review packet not found: {PACKET_PATH}")

    packet = json.loads(PACKET_PATH.read_text(encoding="utf-8"))
    if packet.get("experiment_id") != EXPERIMENT_ID:
        raise ValueError("Packet is not reproduced Mutation-002 v2.")
    if packet.get("target_node_id") != TARGET_NODE_ID:
        raise ValueError("Mutation-002 v2 target does not match.")
    if packet.get("experiment_outcome") != "test_regression_observed":
        raise ValueError("The reproduced experiment did not observe a regression.")
    if FAILING_TEST not in packet.get("newly_failing_tests", []):
        raise ValueError("Expected import-resolution regression is absent.")

    candidates = {
        item["candidate_node_id"]: item
        for item in packet.get("candidates", [])
    }
    candidate = candidates.get(CANDIDATE_NODE_ID)
    if candidate is None:
        raise ValueError("Approved analyze_dependencies candidate is absent.")
    if candidate.get("review_status") != "pending":
        raise ValueError("Approved candidate is not pending review.")
    if candidate.get("executed_by_newly_failing_test") is not True:
        raise ValueError("Candidate was not recorded as executed.")
    if candidate.get("static_bfs_reachable") is not True:
        raise ValueError("Candidate was not recorded as BFS-reachable.")

    file_sources = collect_verified_sources()
    expected_hash = packet.get("source_snapshot_sha256")
    actual_hash = source_snapshot_hash(file_sources)
    if not expected_hash or actual_hash != expected_hash:
        raise ValueError(
            "Reproduced Mutation-002 v2 source snapshot hash mismatch. "
            f"Expected {expected_hash!r}; found {actual_hash!r}. "
            "No label or dataset entry was written."
        )

    graph = build_function_graph(analyze_dependencies(file_sources))
    features = extract_node_features(graph, file_sources)
    graph_node_ids = {node["id"] for node in graph.get("nodes", [])}
    if TARGET_NODE_ID not in graph_node_ids:
        raise ValueError("Nested helper target is absent from verified graph.")
    if CANDIDATE_NODE_ID not in graph_node_ids:
        raise ValueError("Enclosing caller is absent from verified graph.")

    if OUTPUT_PATH.exists():
        existing = load_examples_jsonl(OUTPUT_PATH)
        duplicate = any(
            row.get("experiment_id") == EXPERIMENT_ID
            and row.get("target", {}).get("node_id") == TARGET_NODE_ID
            and row.get("candidate", {}).get("node_id") == CANDIDATE_NODE_ID
            for row in existing
        )
        if duplicate:
            raise ValueError(
                "Mutation-002 v2 candidate already exists in the reviewed "
                "dataset; refusing to append a duplicate."
            )

    rationale = (
        "The controlled mutation changes the nested matching_module_files "
        "helper from suffix matching to prefix matching. The newly failing "
        "test imports calculate_total from alpha.py while a duplicate "
        "calculate_total exists in beta.py, then asserts that the resolved "
        "definition is sample_project/alpha.py and the resolution reason is "
        "from_import. The enclosing analyze_dependencies function invokes "
        "matching_module_files while resolving that from-import. The mutant "
        "breaks this resolution path and the test's assertions fail. The "
        "candidate is recorded as executed by the newly failing test and "
        "reverse-BFS-reachable from the mutated helper. These independent "
        "execution and graph-path observations corroborate the direct "
        "mutation-to-test causal link."
    )

    example = adjudicate_candidate(
        packet,
        graph,
        features,
        CANDIDATE_NODE_ID,
        impact_label=1,
        reviewer=REVIEWER_ID,
        rationale=rationale,
        evidence={
            "failing_test": FAILING_TEST,
            "assertions": [
                "matching_calls[0]['definition_file'] == 'sample_project/alpha.py'",
                "matching_calls[0]['resolution_reason'] == 'from_import'",
            ],
            "baseline_passed": True,
            "mutant_passed": False,
            "candidate_executed_by_newly_failing_test": True,
            "static_bfs_reachable": True,
            "source_snapshot_sha256": expected_hash,
            "attribution_basis": (
                "The mutated nested helper is invoked by analyze_dependencies "
                "during from-import resolution. The failing test's expected "
                "module-specific resolution is broken by the mutation. "
                "Execution coverage and the reverse-BFS caller path both "
                "corroborate the direct causal explanation."
            ),
        },
    )

    append_examples_jsonl(OUTPUT_PATH, [example])
    PACKET_PATH.write_text(
        json.dumps(packet, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print("MANUAL REVIEW: completed")
    print("EXPERIMENT:", EXPERIMENT_ID)
    print("SOURCE SNAPSHOT SHA256:", expected_hash)
    print("TARGET:", TARGET_NODE_ID)
    print("CANDIDATE:", CANDIDATE_NODE_ID)
    print("CANDIDATE EXECUTED:", candidate["executed_by_newly_failing_test"])
    print("STATIC BFS REACHABLE:", candidate["static_bfs_reachable"])
    print("IMPACT LABEL:", example["impact_label"])
    print("LABEL SOURCE:", example["label_source"])
    print("REVIEWER:", REVIEWER_ID)
    print("UPDATED PACKET:", PACKET_PATH)
    print("APPENDED DATASET:", OUTPUT_PATH)
    print("OTHER CANDIDATES: unchanged and unknown")


if __name__ == "__main__":
    main()
