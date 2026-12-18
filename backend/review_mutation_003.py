"""Apply the explicitly approved manual attribution for Mutation-003.

The packet may refer to an earlier committed source revision. This script
locates that exact revision by reproducing the packet's source hash from Git
history, then rebuilds graph/features from that historical source snapshot.
It never substitutes current code or infers labels from coverage alone.
"""

import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

from attribution_review import adjudicate_candidate
from dependency_analyzer import analyze_dependencies
from feature_extractor import extract_node_features
from graph_builder import build_function_graph
from impact_dataset import append_examples_jsonl, load_examples_jsonl


ROOT = Path(__file__).resolve().parent
PACKET_PATH = ROOT / "data" / "review_packets" / "mutation-003.json"
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

TARGET_NODE_ID = "impact_analyzer.py::analyze_change_impact::5"
CANDIDATE_NODE_ID = "agent.py::run_code_agent.create_impact_report::167"
FAILING_TEST = (
    "tests.test_agent.TestAgentWorkflowOptimization."
    "test_tools_return_structured_evidence_with_zero_nested_gemini_calls"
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


def _git(*args, cwd):
    result = subprocess.run(
        ["git", *args], cwd=cwd, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return result.stdout


def _sources_from_archive(commit, repository_root, backend_relative):
    archive = _git("archive", "--format=tar", commit, backend_relative,
                   cwd=repository_root)
    sources = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        for member in bundle.getmembers():
            if not member.isfile() or not member.name.endswith(".py"):
                continue
            relative = Path(member.name).relative_to(backend_relative)
            if any(part in EXCLUDED_DIRECTORIES for part in relative.parts):
                continue
            if relative.name == "review_mutation_003.py":
                continue
            stream = bundle.extractfile(member)
            if stream is None:
                continue
            sources[relative.as_posix()] = stream.read().decode("utf-8")
    return sources


def find_matching_committed_snapshot(expected_hash):
    repository_root = Path(
        _git("rev-parse", "--show-toplevel", cwd=ROOT).decode().strip()
    )
    backend_relative = ROOT.resolve().relative_to(repository_root).as_posix()
    commits = _git(
        "rev-list", "--all", "--", backend_relative, cwd=repository_root
    ).decode().splitlines()

    for commit in commits:
        sources = _sources_from_archive(
            commit, repository_root, backend_relative
        )
        if sources and source_snapshot_hash(sources) == expected_hash:
            return commit, sources

    raise ValueError(
        "The packet's source hash was not found in committed Git history. "
        "The experiment snapshot may have included uncommitted source files; "
        "no label or dataset entry was written."
    )


def main():
    if not PACKET_PATH.is_file():
        raise FileNotFoundError(f"Review packet not found: {PACKET_PATH}")

    packet = json.loads(PACKET_PATH.read_text(encoding="utf-8"))
    if packet.get("target_node_id") != TARGET_NODE_ID:
        raise ValueError("Mutation-003 packet target does not match the expected target.")
    if packet.get("experiment_id") != "mutation-003":
        raise ValueError("The supplied packet is not mutation-003.")
    if packet.get("experiment_outcome") != "test_regression_observed":
        raise ValueError("Mutation-003 does not record an observed regression.")
    if FAILING_TEST not in packet.get("newly_failing_tests", []):
        raise ValueError("The expected agent regression is absent from the packet.")

    candidates = {
        item["candidate_node_id"]: item
        for item in packet.get("candidates", [])
    }
    if CANDIDATE_NODE_ID not in candidates:
        raise ValueError("The approved candidate is missing from the review packet.")

    candidate = candidates[CANDIDATE_NODE_ID]
    if candidate.get("review_status") != "pending":
        raise ValueError("The candidate is not pending review.")
    if candidate.get("executed_by_newly_failing_test") is not True:
        raise ValueError("The candidate was not recorded as executed.")
    if candidate.get("static_bfs_reachable") is not True:
        raise ValueError("The candidate is not recorded as BFS-reachable.")

    expected_hash = packet.get("source_snapshot_sha256")
    if not expected_hash:
        raise ValueError("The packet does not contain a source snapshot hash.")

    commit, file_sources = find_matching_committed_snapshot(expected_hash)
    graph = build_function_graph(analyze_dependencies(file_sources))
    features = extract_node_features(graph, file_sources)
    graph_node_ids = {node["id"] for node in graph.get("nodes", [])}
    if TARGET_NODE_ID not in graph_node_ids:
        raise ValueError("Target node is absent from the matched historical graph.")
    if CANDIDATE_NODE_ID not in graph_node_ids:
        raise ValueError("Candidate node is absent from the matched historical graph.")

    if OUTPUT_PATH.exists():
        existing = load_examples_jsonl(OUTPUT_PATH)
        duplicate = any(
            row.get("experiment_id") == "mutation-003"
            and row.get("target", {}).get("node_id") == TARGET_NODE_ID
            and row.get("candidate", {}).get("node_id") == CANDIDATE_NODE_ID
            for row in existing
        )
        if duplicate:
            raise ValueError(
                "This target/candidate pair is already in the reviewed dataset; "
                "refusing to append a duplicate."
            )

    example = adjudicate_candidate(
        packet, graph, features, CANDIDATE_NODE_ID,
        impact_label=1, reviewer=REVIEWER_ID,
        rationale=(
            "The controlled mutant disables enqueueing caller definitions "
            "for further BFS traversal. The baseline passes, while this mutant "
            "causes the agent workflow test to fail its assertion that "
            "create_impact_report returns exactly two affected functions for "
            "calculate_total. create_impact_report consumes the changed "
            "analyzer result and is itself executed by the newly failing test."
        ),
        evidence={
            "failing_test": FAILING_TEST,
            "assertion": (
                "self.assertEqual(report_out['static_impact']['affected_count'], 2)"
            ),
            "baseline_passed": True,
            "mutant_passed": False,
            "mutation": (
                "Prevent caller definitions from being enqueued after "
                "recording direct callers."
            ),
            "attribution_basis": (
                "The failing assertion checks the static impact result returned "
                "through create_impact_report; execution coverage alone was "
                "not used as the label basis."
            ),
            "source_snapshot_commit": commit,
        },
    )

    append_examples_jsonl(OUTPUT_PATH, [example])
    PACKET_PATH.write_text(
        json.dumps(packet, indent=2, ensure_ascii=False) + "\\n",
        encoding="utf-8",
    )

    print("MANUAL REVIEW: completed")
    print("EXPERIMENT: mutation-003")
    print("SOURCE SNAPSHOT COMMIT:", commit)
    print("CANDIDATE:", CANDIDATE_NODE_ID)
    print("IMPACT LABEL:", example["impact_label"])
    print("LABEL SOURCE:", example["label_source"])
    print("REVIEWER:", REVIEWER_ID)
    print("UPDATED PACKET:", PACKET_PATH)
    print("APPENDED DATASET:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
