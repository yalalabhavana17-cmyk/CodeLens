"""Manually adjudicate the approved candidate in reproduced Mutation-002.

The exact source snapshot is reconstructed from the working tree, excluding
this post-experiment reviewer. No label or dataset write occurs unless the
packet hash, experiment, target, and candidate evidence all validate.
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
    ROOT / "data" / "review_packets" / "mutation-002-reproduced.json"
)
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

EXPERIMENT_ID = "mutation-002-reproduced"
TARGET_NODE_ID = "dependency_analyzer.py::analyze_dependencies::6"
CANDIDATE_NODE_ID = (
    "dependency_analyzer.py::analyze_dependencies.matching_module_files::104"
)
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
    """Recreate run_mutation_002.py's collector, excluding this later file."""
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        if path.name == "review_reproduced_mutation_002.py":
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
        raise ValueError("Packet is not reproduced Mutation-002.")
    if packet.get("target_node_id") != TARGET_NODE_ID:
        raise ValueError("Reproduced Mutation-002 target does not match.")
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
        raise ValueError("Approved matching_module_files candidate is absent.")
    if candidate.get("review_status") != "pending":
        raise ValueError("Approved candidate is not pending review.")
    if candidate.get("executed_by_newly_failing_test") is not True:
        raise ValueError("Candidate was not recorded as executed.")
    # The graph's target is the enclosing analyze_dependencies function.
    # The nested helper is called by that target, not a caller of the target.
    # Therefore it is expected not to appear in the target's reverse BFS.
    if candidate.get("static_bfs_reachable") is not False:
        raise ValueError("Candidate BFS status differs from the reproduced evidence.")

    file_sources = collect_verified_sources()
    expected_hash = packet.get("source_snapshot_sha256")
    actual_hash = source_snapshot_hash(file_sources)
    if not expected_hash or actual_hash != expected_hash:
        raise ValueError(
            "Reproduced Mutation-002 source snapshot hash mismatch. "
            f"Expected {expected_hash!r}; found {actual_hash!r}. "
            "No label or dataset entry was written."
        )

    graph = build_function_graph(analyze_dependencies(file_sources))
    features = extract_node_features(graph, file_sources)
    graph_node_ids = {node["id"] for node in graph.get("nodes", [])}
    if TARGET_NODE_ID not in graph_node_ids:
        raise ValueError("Target is absent from the verified source snapshot.")
    if CANDIDATE_NODE_ID not in graph_node_ids:
        raise ValueError("Candidate is absent from the verified source snapshot.")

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
                "Reproduced Mutation-002 candidate already exists in the "
                "reviewed dataset; refusing to append a duplicate."
            )

    rationale = (
        "The controlled mutation changes the nested matching_module_files "
        "helper from suffix matching to prefix matching. The newly failing "
        "test imports calculate_total from alpha.py while a duplicate "
        "calculate_total exists in beta.py, then asserts that the resolved "
        "definition is sample_project/alpha.py and the resolution reason is "
        "from_import. The helper is the exact changed behavior, and the "
        "reproduced packet records it as executed by the newly failing test. "
        "The candidate is not reverse-BFS-reachable from the enclosing "
        "analyze_dependencies target: the helper is called by that enclosing "
        "function, rather than being a caller of it. BFS status is retained "
        "as false and is not used as the basis for this positive attribution."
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
            "static_bfs_reachable": False,
            "source_snapshot_sha256": expected_hash,
            "attribution_basis": (
                "Direct mutation-to-test causal link: the changed helper's "
                "module path matching determines which duplicate definition "
                "the failing import-resolution assertions expect. Execution "
                "coverage corroborates the link; BFS reachability is not "
                "claimed."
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
