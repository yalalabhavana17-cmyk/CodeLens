"""Apply the user-approved positive attribution for Mutation-025.

Only build_attribution_review is labeled positive. All other candidates remain
unknown. The pre-review source snapshot must match before any writes.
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
PACKET_PATH = ROOT / "data" / "review_packets" / "mutation-025.json"
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

EXPERIMENT_ID = "mutation-025"
TARGET_NODE_ID = "attribution_review.py::_coverage_node_ids::19"
CANDIDATE_NODE_ID = "attribution_review.py::build_attribution_review::71"
REQUIRED_FAILING_TESTS = {
    "tests.test_attribution_review.TestAttributionReview.test_maps_nested_runtime_qualname_to_ast_graph_node",
}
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
    """Recreate the mutation batch collector, excluding this reviewer."""
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        if path.name == "review_mutation_025.py":
            continue
        sources[path.relative_to(ROOT).as_posix()] = path.read_text(
            encoding="utf-8"
        )
    return sources


def verify_direct_call_relationship(source):
    """Verify build_attribution_review directly uses the mutated helper."""
    tree = ast.parse(source)
    functions = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "build_attribution_review"
    ]
    if len(functions) != 1:
        raise ValueError("Expected exactly one build_attribution_review definition.")

    outer = functions[0]
    calls_helper = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_coverage_node_ids"
        for node in ast.walk(outer)
    )
    if not calls_helper:
        raise ValueError(
            "build_attribution_review no longer directly invokes _coverage_node_ids."
        )

    helper_functions = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "_coverage_node_ids"
    ]
    if len(helper_functions) != 1:
        raise ValueError("Expected exactly one _coverage_node_ids definition.")

    helper_source = ast.get_source_segment(source, helper_functions[0]) or ""
    expected_line = 'normalized_name = qualified_name.replace(".<locals>.", ".")'
    if expected_line not in helper_source:
        raise ValueError(
            "The original nested-qualname normalization is not present; "
            "the source may still be mutated or has changed."
        )


def main():
    if not PACKET_PATH.is_file():
        raise FileNotFoundError(f"Review packet not found: {PACKET_PATH}")

    packet = json.loads(PACKET_PATH.read_text(encoding="utf-8"))
    if packet.get("experiment_id") != EXPERIMENT_ID:
        raise ValueError("Packet is not Mutation-025.")
    if packet.get("target_node_id") != TARGET_NODE_ID:
        raise ValueError("Mutation-025 target does not match.")
    if packet.get("experiment_outcome") != "test_regression_observed":
        raise ValueError("Mutation-025 did not observe a valid regression.")
    if not REQUIRED_FAILING_TESTS.issubset(
        set(packet.get("newly_failing_tests", []))
    ):
        raise ValueError("The expected nested-qualname regression is absent.")

    candidates = {
        item["candidate_node_id"]: item
        for item in packet.get("candidates", [])
    }
    candidate = candidates.get(CANDIDATE_NODE_ID)
    if candidate is None:
        raise ValueError("Approved build_attribution_review candidate is absent.")
    if candidate.get("review_status") != "pending":
        raise ValueError("Approved candidate is not pending review.")
    if candidate.get("executed_by_newly_failing_test") is not True:
        raise ValueError("Candidate was not recorded as executed.")
    if candidate.get("static_bfs_reachable") is not True:
        raise ValueError("Candidate was not recorded as BFS-reachable.")

    expected_hash = packet.get("source_snapshot_sha256")
    file_sources = collect_verified_sources()
    actual_hash = source_snapshot_hash(file_sources)
    if not expected_hash or actual_hash != expected_hash:
        raise ValueError(
            "Mutation-025 source snapshot hash mismatch. "
            f"Expected {expected_hash!r}; found {actual_hash!r}. "
            "No label or dataset entry was written."
        )

    source = file_sources.get("attribution_review.py")
    if source is None:
        raise ValueError("attribution_review.py is absent from the verified snapshot.")
    verify_direct_call_relationship(source)

    graph = build_function_graph(analyze_dependencies(file_sources))
    features = extract_node_features(graph, file_sources)
    graph_node_ids = {node["id"] for node in graph.get("nodes", [])}
    if TARGET_NODE_ID not in graph_node_ids:
        raise ValueError("Mutated _coverage_node_ids target is absent.")
    if CANDIDATE_NODE_ID not in graph_node_ids:
        raise ValueError("Approved build_attribution_review candidate is absent.")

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
                "Mutation-025 target/candidate pair is already in the reviewed "
                "dataset; refusing to append a duplicate."
            )

    rationale = (
        "build_attribution_review directly calls _coverage_node_ids to map "
        "runtime coverage identifiers to AST graph-node identifiers before "
        "constructing the candidate execution set. The mutation removes the "
        "dot separator around Python's runtime <locals> marker, so nested "
        "runtime qualnames no longer normalize to their AST qualified names. "
        "The newly failing test specifically verifies that a nested runtime "
        "qualname maps to its corresponding AST graph node. The packet records "
        "build_attribution_review as both executed by that failing test and "
        "BFS-reachable from the mutated helper. The direct source call and "
        "test assertion establish the causal relationship; execution and BFS "
        "are corroborating evidence, not standalone proof."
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
            "failing_tests": sorted(REQUIRED_FAILING_TESTS),
            "source_relationship": (
                "attribution_review.py: build_attribution_review directly calls "
                "_coverage_node_ids(raw_executed, nodes) and uses the returned "
                "IDs to construct executed_ids."
            ),
            "mutation": (
                'normalized_name = qualified_name.replace(".<locals>.", ".") '
                "was changed to remove the dots around <locals>."
            ),
            "baseline_passed": True,
            "mutant_passed": False,
            "candidate_executed_by_newly_failing_test": True,
            "static_bfs_reachable": True,
            "source_snapshot_sha256": expected_hash,
            "attribution_basis": (
                "The failing test exercises nested runtime-qualname mapping; "
                "the AST-verified direct invocation connects that mapping "
                "helper to build_attribution_review's execution-candidate "
                "construction."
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
