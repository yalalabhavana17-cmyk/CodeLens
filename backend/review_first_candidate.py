"""Human adjudication for the recovered mutation-001 review packet.

This records an explicit reviewer decision for one candidate. Review the
packet, failing-test output, and source-level data flow before running.
A test failure or execution coverage alone is not proof of causality.
"""

import hashlib
import json
from pathlib import Path

from attribution_review import adjudicate_candidate
from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph


ROOT = Path(__file__).resolve().parent
PACKET_PATH = ROOT / "data" / "review_packets" / "mutation-001-recovered.json"
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

EXPECTED_SNAPSHOT_HASH = (
    "e572ab900895ed78fbcaec7332ff9037bd611a7029a15fd1e56073f56269fddb"
)
TARGET_ID = "impact_analyzer.py::analyze_change_impact::5"
CANDIDATE_ID = "impact_ai.py::_collect_static_evidence::161"


def source_snapshot_hash(file_sources):
    digest = hashlib.sha256()
    for path, source in sorted(file_sources.items()):
        digest.update(path.replace("\\\\", "/").encode("utf-8"))
        digest.update(bytes([0]))
        digest.update(source.encode("utf-8"))
        digest.update(bytes([0]))
    return digest.hexdigest()


def load_baseline_sources():
    file_sources = {}
    excluded = {".venv", "venv", "__pycache__", ".git"}

    for path in ROOT.rglob("*.py"):
        if any(part in excluded for part in path.parts):
            continue
        relative_path = path.relative_to(ROOT).as_posix()

        # Both helper scripts were added after the recorded experiment.
        if relative_path in {"review_first_candidate.py", "run_first_experiment.py"}:
            continue

        file_sources[relative_path] = path.read_text(encoding="utf-8")

    # Restore the original runner text used in the experiment's snapshot.
    from run_first_experiment import ORIGINAL_RUNNER_SOURCE
    file_sources["run_first_experiment.py"] = ORIGINAL_RUNNER_SOURCE
    return file_sources


def main():
    if not PACKET_PATH.is_file():
        raise FileNotFoundError(
            f"Recovered review packet not found: {PACKET_PATH}. "
            "Run run_first_experiment.py first."
        )

    packet = json.loads(PACKET_PATH.read_text(encoding="utf-8"))
    sources = load_baseline_sources()
    actual_hash = source_snapshot_hash(sources)

    if actual_hash != EXPECTED_SNAPSHOT_HASH:
        raise RuntimeError(
            f"Source snapshot mismatch: {actual_hash}. "
            "No label was written."
        )
    if packet.get("source_snapshot_sha256") != EXPECTED_SNAPSHOT_HASH:
        raise RuntimeError("Review packet is not from the expected snapshot.")
    if packet.get("experiment_outcome") != "test_regression_observed":
        raise RuntimeError("Packet does not record the expected regression.")
    if OUTPUT_PATH.exists():
        raise FileExistsError(
            f"Refusing to append or overwrite existing dataset: {OUTPUT_PATH}"
        )

    dependencies = analyze_dependencies(sources)
    graph = build_function_graph(dependencies)
    features = extract_node_features(graph, sources)
    node_ids = {node["id"] for node in graph.get("nodes", [])}

    if TARGET_ID not in node_ids or CANDIDATE_ID not in node_ids:
        raise ValueError("Expected target/candidate node is missing from graph.")

    candidate = next(
        (item for item in packet.get("candidates", [])
         if item.get("candidate_node_id") == CANDIDATE_ID),
        None,
    )
    if candidate is None:
        raise ValueError("Candidate is not present in recovered packet.")
    if candidate.get("review_status") != "pending":
        raise ValueError("Candidate is not pending review.")

    print("Candidate:", CANDIDATE_ID)
    print("Executed by newly failing test:",
          candidate.get("executed_by_newly_failing_test"))
    print("Static BFS reachable:", candidate.get("static_bfs_reachable"))
    print("Newly failing tests:")
    for test_id in packet.get("newly_failing_tests", []):
        print(" -", test_id)
    print("\nIMPORTANT: confirm the source-level causal link before proceeding.")
    confirmation = input(
        "Have you independently reviewed the evidence and approve label 1? "
        "Type YES to record this human decision: "
    )
    if confirmation.strip() != "YES":
        print("No label written. Candidate remains pending.")
        return

    example = adjudicate_candidate(
        packet,
        graph,
        features,
        CANDIDATE_ID,
        impact_label=1,
        reviewer="human_reviewer_1",
        rationale=(
            "Reviewer-approved positive attribution: _collect_static_evidence "
            "consumes affected_components relationship data produced by "
            "analyze_change_impact and propagates it into source evidence "
            "definitions and call-site relationship fields. The reviewer "
            "must verify this data flow against the baseline and mutant "
            "implementations before approving this label."
        ),
        evidence={
            "mutation_file": "impact_analyzer.py",
            "mutation_target": TARGET_ID,
            "candidate_file": "impact_ai.py",
            "candidate_function": "_collect_static_evidence",
            "candidate_definition_line": 161,
            "evidence_type": "reviewed_downstream_behavioral_propagation",
            "changed_data": "affected_components[].relationship",
            "observed_outputs": [
                "definitions[].role",
                "call_sites[].relationship",
            ],
            "supporting_tests": list(packet.get("newly_failing_tests", [])),
            "review_note": (
                "Execution by a failing test is supporting evidence, "
                "not proof of causality."
            ),
        },
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(example) + "\n", encoding="utf-8")
    PACKET_PATH.write_text(
        json.dumps(packet, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print("\nAdjudication recorded.")
    print("Impact label:", example["impact_label"])
    print("Label source:", example["label_source"])
    print("Dataset row:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
