"""Reconstruct and rerun the original CodeLens mutation-001 experiment.

The original review packet was untracked and is not recoverable from Git.
This script reconstructs the recorded source snapshot, verifies its SHA-256,
and writes a NEW packet without overwriting the user's existing artifacts.
Run only against this trusted repository and its tests.
"""

import hashlib
import json
from pathlib import Path

from mutation_experiment_workflow import run_reviewable_mutation_experiment


ROOT = Path(__file__).resolve().parent
EXPECTED_SNAPSHOT_HASH = (
    "e572ab900895ed78fbcaec7332ff9037bd611a7029a15fd1e56073f56269fddb"
)
PACKET_PATH = ROOT / "data" / "review_packets" / "mutation-001-recovered.json"

# The original runner was part of the original source snapshot. Its local
# untracked copy was later edited, so use its recorded original contents here.
ORIGINAL_RUNNER_SOURCE = "from pathlib import Path\n\nfrom mutation_experiment_workflow import (\n    run_reviewable_mutation_experiment,\n)\n\nROOT = Path(__file__).resolve().parent\n\nfile_sources = {}\n\nfor path in ROOT.rglob(\"*.py\"):\n    if any(\n        part in {\".venv\", \"venv\", \"__pycache__\", \".git\"}\n        for part in path.parts\n    ):\n        continue\n\n    relative_path = path.relative_to(ROOT).as_posix()\n    file_sources[relative_path] = path.read_text(encoding=\"utf-8\")\n\nresult = run_reviewable_mutation_experiment(\n    repository_root=str(ROOT),\n    file_sources=file_sources,\n    relative_file=\"impact_analyzer.py\",\n    old_text='\"direct_caller\" if depth == 0',\n    new_text='\"direct_caller\" if depth > 0',\n    repository_id=\"codelens\",\n    experiment_id=\"mutation-001\",\n    target_node_id=\"impact_analyzer.py::analyze_change_impact::5\",\n    test_start_dir=\"tests\",\n    pattern=\"test_*.py\",\n    timeout_seconds=180,\n    review_packet_path=\"data/review_packets/mutation-001.json\",\n)\n\nprint(\"\\nFULL EXPERIMENT RESULT\")\nprint(\"=======================\")\nprint(result)\n"


def source_snapshot_hash(file_sources):
    digest = hashlib.sha256()
    for path, source in sorted(file_sources.items()):
        digest.update(path.replace("\\\\", "/").encode("utf-8"))
        digest.update(bytes([0]))
        digest.update(source.encode("utf-8"))
        digest.update(bytes([0]))
    return digest.hexdigest()


def load_original_sources():
    file_sources = {}
    excluded = {".venv", "venv", "__pycache__", ".git"}

    for path in ROOT.rglob("*.py"):
        if any(part in excluded for part in path.parts):
            continue
        relative_path = path.relative_to(ROOT).as_posix()

        # Added after mutation-001; it must not enter the original graph.
        if relative_path == "review_first_candidate.py":
            continue

        if relative_path == "run_first_experiment.py":
            file_sources[relative_path] = ORIGINAL_RUNNER_SOURCE
        else:
            file_sources[relative_path] = path.read_text(encoding="utf-8")

    return file_sources


def main():
    if PACKET_PATH.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing recovery packet: {PACKET_PATH}"
        )

    file_sources = load_original_sources()
    actual_hash = source_snapshot_hash(file_sources)

    print("ORIGINAL SOURCE SNAPSHOT VERIFICATION")
    print("=====================================")
    print("Python files:", len(file_sources))
    print("Expected:", EXPECTED_SNAPSHOT_HASH)
    print("Actual:  ", actual_hash)

    if actual_hash != EXPECTED_SNAPSHOT_HASH:
        raise RuntimeError(
            "Snapshot mismatch. No mutation experiment was started. "
            "Do not remove or bypass this check."
        )

    print("\nSnapshot verified.")
    print("A new packet will be written to:", PACKET_PATH)
    print("Existing mutation-001*.json files will not be modified.")

    result = run_reviewable_mutation_experiment(
        repository_root=str(ROOT),
        file_sources=file_sources,
        relative_file="impact_analyzer.py",
        old_text='"direct_caller" if depth == 0',
        new_text='"direct_caller" if depth > 0',
        repository_id="codelens",
        experiment_id="mutation-001",
        target_node_id="impact_analyzer.py::analyze_change_impact::5",
        test_start_dir="tests",
        pattern="test_*.py",
        timeout_seconds=180,
        review_packet_path=str(PACKET_PATH),
    )

    packet = result.get("review_packet")
    if packet is None:
        raise RuntimeError(
            "Experiment completed without a review packet. Inspect the result."
        )

    print("\nEXPERIMENT SUMMARY")
    print("==================")
    print("Outcome:", packet.get("experiment_outcome"))
    print("Newly failing tests:", len(packet.get("newly_failing_tests", [])))
    print("Candidates:", len(packet.get("candidates", [])))
    print("Snapshot hash:", packet.get("source_snapshot_sha256"))
    print("Saved packet:", PACKET_PATH)


if __name__ == "__main__":
    main()
