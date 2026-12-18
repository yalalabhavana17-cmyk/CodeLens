"""Manually adjudicate the approved candidate in Mutation-002.

The packet's exact source snapshot is verified before any dataset or packet
write. Only matching_module_files is labeled positive; other candidates stay
unknown.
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
PACKET_PATH = ROOT / "data" / "review_packets" / "mutation-002.json"
OUTPUT_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"

EXPERIMENT_ID = "mutation-002"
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


def _git(*args, cwd):
    result = subprocess.run(
        ["git", *args], cwd=cwd, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return result.stdout


def _sources_from_working_tree():
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        if path.name == "review_mutation_002.py":
            continue
        sources[path.relative_to(ROOT).as_posix()] = path.read_text(
            encoding="utf-8"
        )
    return sources


def _sources_from_archive(commit, repository_root, backend_relative):
    archive = _git(
        "archive", "--format=tar", commit, backend_relative,
        cwd=repository_root,
    )
    sources = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        for member in bundle.getmembers():
            if not member.isfile() or not member.name.endswith(".py"):
                continue
            relative = Path(member.name).relative_to(backend_relative)
            if any(part in EXCLUDED_DIRECTORIES for part in relative.parts):
                continue
            if relative.name == "review_mutation_002.py":
                continue
            stream = bundle.extractfile(member)
            if stream is not None:
                sources[relative.as_posix()] = stream.read().decode("utf-8")
    return sources


def _find_snapshot(expected_hash):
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
        "Mutation-002 source hash was not found in working tree or committed "
        "Git history. No label or dataset entry was written."
    )


def main():
    if not PACKET_PATH.is_file():
        raise FileNotFoundError(f"Review packet not found: {PACKET_PATH}")

    packet = json.loads(PACKET_PATH.read_text(encoding="utf-8"))
    if packet.get("experiment_id") != EXPERIMENT_ID:
        raise ValueError("Packet is not Mutation-002.")
    if packet.get("target_node_id") != TARGET_NODE_ID:
        raise ValueError("Mutation-002 target node does not match.")
    if packet.get("experiment_outcome") != "test_regression_observed":
        raise ValueError("Mutation-002 did not record a test regression.")
    if FAILING_TEST not in packet.get("newly_failing_tests", []):
        raise ValueError("Expected import-resolution test is absent.")

    candidates = {
        item["candidate_node_id"]: item
        for item in packet.get("candidates", [])
    }
    candidate = candidates.get(CANDIDATE_NODE_ID)
    if candidate is None:
        raise ValueError("Approved matching_module_files candidate is absent.")
    if candidate.get("review_status") != "pending":
        raise ValueError("Candidate is not pending manual review.")
    if candidate.get("static_bfs_reachable") is not True:
        raise ValueError("Candidate is not recorded as BFS-reachable.")
    if candidate.get("executed_by_newly_failing_test") is not False:
        raise ValueError(
            "Candidate execution status differs from the evidence reviewed."
        )

    expected_hash = packet.get("source_snapshot_sha256")
    if not expected_hash:
        raise ValueError("Packet has no source snapshot hash.")

    file_sources = _sources_from_working_tree()
    if source_snapshot_hash(file_sources) == expected_hash:
        commit = _git("rev-parse", "HEAD", cwd=ROOT).decode().strip()
    else:
        commit, file_sources = _find_snapshot(expected_hash)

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
                "Mutation-002 candidate is already in the reviewed dataset; "
                "refusing to append a duplicate."
            )

    rationale = (
        "The mutation changes matching_module_files from suffix matching to "
        "prefix matching. The failing test imports calculate_total from "
        "alpha.py while a duplicate definition exists in beta.py, then asserts "
        "that the resolved definition is sample_project/alpha.py and that the "
        "resolution reason is from_import. The changed helper's path matching "
        "prevents that intended module match. The packet records this candidate "
        "as BFS-reachable but not observed in the failing test's execution "
        "coverage; the positive label is based on the direct mutation-to-"
        "assertion causal link, not on execution coverage."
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
            "candidate_executed_by_newly_failing_test": False,
            "static_bfs_reachable": True,
            "source_snapshot_sha256": expected_hash,
            "source_snapshot_commit": commit,
            "attribution_basis": (
                "The changed path-matching helper is the behavior directly "
                "tested by the failing import-resolution assertions. Coverage "
                "was not treated as proof of causality."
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
    print("SOURCE SNAPSHOT COMMIT:", commit)
    print("SOURCE SNAPSHOT SHA256:", expected_hash)
    print("CANDIDATE:", CANDIDATE_NODE_ID)
    print("CANDIDATE EXECUTED:", candidate["executed_by_newly_failing_test"])
    print("IMPACT LABEL:", example["impact_label"])
    print("LABEL SOURCE:", example["label_source"])
    print("REVIEWER:", REVIEWER_ID)
    print("UPDATED PACKET:", PACKET_PATH)
    print("APPENDED DATASET:", OUTPUT_PATH)
    print("OTHER CANDIDATES: unchanged and unknown")


if __name__ == "__main__":
    main()
