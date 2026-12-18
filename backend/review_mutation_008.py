"""Apply the user-approved positive attribution for Mutation-008.

Only _metrics_for_function is labeled positive. All other candidates remain
unknown. The exact pre-review source snapshot must match before any writes.
"""

import ast
import hashlib
import json
from pathlib import Path

from attribution_review import adjudicate_candidate
from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph
from impact_dataset import append_examples_jsonl, load_examples_jsonl


ROOT = Path(__file__).resolve().parent
PACKET_PATH = ROOT / "data" / "review_packets" / "mutation-008.json"
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

EXPERIMENT_ID = "mutation-008"
TARGET_NODE_ID = "feature_extractor.py::_FunctionBodyMetrics.__init__::30"
CANDIDATE_NODE_ID = "feature_extractor.py::_metrics_for_function::137"
FAILING_TEST = (
    "tests.test_feature_extractor.TestNodeFeatureExtraction."
    "test_metrics_for_method_are_counted"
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
    """Recreate run_mutation_008.py's collector, excluding this reviewer."""
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        if path.name == "review_mutation_008.py":
            continue
        sources[path.relative_to(ROOT).as_posix()] = path.read_text(
            encoding="utf-8"
        )
    return sources


def verify_implicit_constructor_call(source):
    """Confirm the approved function instantiates the mutated metrics class."""
    tree = ast.parse(source)
    matches = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "_metrics_for_function"
    ]
    if len(matches) != 1:
        raise ValueError("Expected exactly one _metrics_for_function definition.")
    calls_constructor = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_FunctionBodyMetrics"
        for node in ast.walk(matches[0])
    )
    if not calls_constructor:
        raise ValueError(
            "_metrics_for_function no longer instantiates _FunctionBodyMetrics."
        )


def main():
    if not PACKET_PATH.is_file():
        raise FileNotFoundError(f"Review packet not found: {PACKET_PATH}")

    packet = json.loads(PACKET_PATH.read_text(encoding="utf-8"))
    if packet.get("experiment_id") != EXPERIMENT_ID:
        raise ValueError("Packet is not Mutation-008.")
    if packet.get("target_node_id") != TARGET_NODE_ID:
        raise ValueError("Mutation-008 target does not match.")
    if packet.get("experiment_outcome") != "test_regression_observed":
        raise ValueError("Mutation-008 did not observe a valid regression.")
    if FAILING_TEST not in packet.get("newly_failing_tests", []):
        raise ValueError("Expected method-metrics regression is absent.")

    candidates = {
        item["candidate_node_id"]: item
        for item in packet.get("candidates", [])
    }
    candidate = candidates.get(CANDIDATE_NODE_ID)
    if candidate is None:
        raise ValueError("Approved _metrics_for_function candidate is absent.")
    if candidate.get("review_status") != "pending":
        raise ValueError("Approved candidate is not pending review.")
    if candidate.get("executed_by_newly_failing_test") is not True:
        raise ValueError("Candidate was not recorded as executed.")
    if candidate.get("static_bfs_reachable") is not False:
        raise ValueError(
            "Expected the implicit constructor relationship to be outside "
            "the recorded static BFS caller set."
        )

    expected_hash = packet.get("source_snapshot_sha256")
    file_sources = collect_verified_sources()
    actual_hash = source_snapshot_hash(file_sources)
    if not expected_hash or actual_hash != expected_hash:
        raise ValueError(
            "Mutation-008 source snapshot hash mismatch. "
            f"Expected {expected_hash!r}; found {actual_hash!r}. "
            "No label or dataset entry was written."
        )

    source = file_sources.get("feature_extractor.py")
    if source is None:
        raise ValueError("feature_extractor.py is absent from the verified snapshot.")
    verify_implicit_constructor_call(source)

    graph = build_function_graph(analyze_dependencies(file_sources))
    features = extract_node_features(graph, file_sources)
    graph_node_ids = {node["id"] for node in graph.get("nodes", [])}
    if TARGET_NODE_ID not in graph_node_ids:
        raise ValueError("Mutated _FunctionBodyMetrics.__init__ target is absent.")
    if CANDIDATE_NODE_ID not in graph_node_ids:
        raise ValueError("Approved _metrics_for_function candidate is absent.")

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
                "Mutation-008 target/candidate pair is already in the reviewed "
                "dataset; refusing to append a duplicate."
            )

    rationale = (
        "The controlled mutation changes the initial cyclomatic complexity "
        "from 1 to 0 in _FunctionBodyMetrics.__init__. The approved "
        "_metrics_for_function directly instantiates _FunctionBodyMetrics, "
        "then reads metrics.complexity into the cyclomatic_complexity feature. "
        "The newly failing test test_metrics_for_method_are_counted asserts "
        "that Calculator.calculate has cyclomatic_complexity equal to 4. "
        "The review packet records _metrics_for_function as executed by the "
        "newly failing test. Static BFS does not record this relationship "
        "because the constructor invocation is implicit in the graph; the "
        "source-level constructor call and consumed metric establish the "
        "attribution rather than coverage alone."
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
            "source_relationship": (
                "_metrics_for_function creates _FunctionBodyMetrics() and "
                "uses metrics.complexity for cyclomatic_complexity."
            ),
            "baseline_passed": True,
            "mutant_passed": False,
            "candidate_executed_by_newly_failing_test": True,
            "static_bfs_reachable": False,
            "source_snapshot_sha256": expected_hash,
            "attribution_basis": (
                "The AST-verified implicit constructor call and downstream "
                "complexity metric use establish a direct source-level "
                "relationship. The failing test asserts the affected metric. "
                "Execution coverage corroborates this attribution but is not "
                "used alone as proof."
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
