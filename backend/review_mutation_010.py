"""Apply the user-approved positive attribution for Mutation-010.

Only analyze_dependencies is labeled positive. All other candidates remain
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
PACKET_PATH = ROOT / "data" / "review_packets" / "mutation-010.json"
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

EXPERIMENT_ID = "mutation-010"
TARGET_NODE_ID = (
    "dependency_analyzer.py::analyze_dependencies.methods_for_class::476"
)
CANDIDATE_NODE_ID = "dependency_analyzer.py::analyze_dependencies::6"
REQUIRED_FAILING_TESTS = {
    "tests.test_advanced_dependencies.TestAdvancedDependencies.test_class_method_resolution",
    "tests.test_agent.TestAgentWorkflowOptimization.test_tools_return_structured_evidence_with_zero_nested_gemini_calls",
    "tests.test_imapact_analysis.TestCodeLensImpactAnalysis.test_direct_and_indirect_callers",
    "tests.test_imapact_analysis.TestCodeLensImpactAnalysis.test_source_evidence_contains_affected_functions",
    "tests.test_imapact_analysis.TestCodeLensImpactAnalysis.test_source_evidence_contains_call_sites",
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
    """Recreate run_mutation_010.py's collector, excluding this reviewer."""
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        if path.name == "review_mutation_010.py":
            continue
        sources[path.relative_to(ROOT).as_posix()] = path.read_text(
            encoding="utf-8"
        )
    return sources


def verify_nested_method_resolution(source):
    """Verify methods_for_class is nested and called by analyze_dependencies."""
    tree = ast.parse(source)
    functions = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "analyze_dependencies"
    ]
    if len(functions) != 1:
        raise ValueError("Expected exactly one analyze_dependencies definition.")

    outer = functions[0]
    nested = [
        node for node in ast.walk(outer)
        if isinstance(node, ast.FunctionDef)
        and node.name == "methods_for_class"
    ]
    if len(nested) != 1:
        raise ValueError("Expected one nested methods_for_class definition.")

    own_method_precedence = any(
        isinstance(node, ast.If)
        and any(
            isinstance(child, ast.Return)
            and isinstance(child.value, ast.Name)
            and child.value.id == "own"
            for child in ast.walk(node)
        )
        for node in ast.walk(nested[0])
    )
    if not own_method_precedence:
        raise ValueError(
            "methods_for_class no longer returns the class's own matching method."
        )

    direct_invocation = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "methods_for_class"
        for node in ast.walk(outer)
        if node is not nested[0]
    )
    if not direct_invocation:
        raise ValueError(
            "analyze_dependencies no longer invokes methods_for_class."
        )


def main():
    if not PACKET_PATH.is_file():
        raise FileNotFoundError(f"Review packet not found: {PACKET_PATH}")

    packet = json.loads(PACKET_PATH.read_text(encoding="utf-8"))
    if packet.get("experiment_id") != EXPERIMENT_ID:
        raise ValueError("Packet is not Mutation-010.")
    if packet.get("target_node_id") != TARGET_NODE_ID:
        raise ValueError("Mutation-010 target does not match.")
    if packet.get("experiment_outcome") != "test_regression_observed":
        raise ValueError("Mutation-010 did not observe a valid regression.")
    if not REQUIRED_FAILING_TESTS.issubset(
        set(packet.get("newly_failing_tests", []))
    ):
        raise ValueError("The expected class-resolution/impact regressions are absent.")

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

    expected_hash = packet.get("source_snapshot_sha256")
    file_sources = collect_verified_sources()
    actual_hash = source_snapshot_hash(file_sources)
    if not expected_hash or actual_hash != expected_hash:
        raise ValueError(
            "Mutation-010 source snapshot hash mismatch. "
            f"Expected {expected_hash!r}; found {actual_hash!r}. "
            "No label or dataset entry was written."
        )

    source = file_sources.get("dependency_analyzer.py")
    if source is None:
        raise ValueError("dependency_analyzer.py is absent from the verified snapshot.")
    verify_nested_method_resolution(source)

    graph = build_function_graph(analyze_dependencies(file_sources))
    features = extract_node_features(graph, file_sources)
    graph_node_ids = {node["id"] for node in graph.get("nodes", [])}
    if TARGET_NODE_ID not in graph_node_ids:
        raise ValueError("Mutated methods_for_class target is absent from the snapshot.")
    if CANDIDATE_NODE_ID not in graph_node_ids:
        raise ValueError("Approved analyze_dependencies candidate is absent.")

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
                "Mutation-010 target/candidate pair is already in the reviewed "
                "dataset; refusing to append a duplicate."
            )

    rationale = (
        "The controlled mutation changes methods_for_class so that it returns "
        "the class's own matching method only when more than one own match "
        "exists. For the normal single-method case, this incorrectly skips the "
        "class's implementation and searches inherited methods instead. "
        "methods_for_class is nested inside analyze_dependencies, and "
        "analyze_dependencies directly invokes it while resolving receiver "
        "method calls. The class-method regression and the impact-analysis "
        "regressions exercise dependency construction through this enclosing "
        "production function. The packet records analyze_dependencies as both "
        "executed by newly failing tests and statically BFS-reachable. The "
        "source-level nested call and changed method-selection behavior "
        "establish attribution; execution and BFS are corroborating evidence, "
        "not standalone proof."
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
                "dependency_analyzer.py: analyze_dependencies defines the "
                "nested methods_for_class helper and calls "
                "selected = methods_for_class(receiver_class) during receiver "
                "method resolution."
            ),
            "baseline_passed": True,
            "mutant_passed": False,
            "candidate_executed_by_newly_failing_test": True,
            "static_bfs_reachable": True,
            "source_snapshot_sha256": expected_hash,
            "attribution_basis": (
                "AST-verified nested helper definition and direct invocation "
                "connect the mutated method-selection logic to the enclosing "
                "analyze_dependencies production function. The class-method "
                "and impact-analysis regressions confirm the affected "
                "dependency-analysis behavior."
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
