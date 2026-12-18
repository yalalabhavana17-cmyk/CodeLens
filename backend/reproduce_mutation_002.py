"""Re-run Mutation-002 against the current committed working tree.

This creates a separate review packet and never overwrites the original
data/review_packets/mutation-002.json packet.
"""

import json
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from graph_builder import build_function_graph
from mutation_experiment_workflow import (
    run_reviewable_mutation_experiment,
)


ROOT = Path(__file__).resolve().parent

EXPERIMENT_ID = "mutation-002-reproduced"
REPOSITORY_ID = "codelens-local"
RELATIVE_FILE = "dependency_analyzer.py"
PACKET_PATH = (
    ROOT / "data" / "review_packets" / "mutation-002-reproduced.json"
)

OLD_TEXT = (
    'str(PurePosixPath(candidate)).endswith(\n'
    '                    "/" + module_path + ".py"\n'
    '                )'
)

NEW_TEXT = (
    'str(PurePosixPath(candidate)).startswith(\n'
    '                    "/" + module_path + ".py"\n'
    '                )'
)

EXCLUDED_DIRECTORIES = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "build",
    "dist",
    ".pytest_cache",
}


def collect_python_sources():
    sources = {}

    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue

        relative_path = path.relative_to(ROOT).as_posix()
        sources[relative_path] = path.read_text(encoding="utf-8")

    return sources


def main():
    file_sources = collect_python_sources()

    if RELATIVE_FILE not in file_sources:
        raise RuntimeError("Mutation target file was not collected.")

    if file_sources[RELATIVE_FILE].count(OLD_TEXT) != 1:
        raise RuntimeError(
            "Expected mutation text must occur exactly once."
        )

    dependencies = analyze_dependencies(file_sources)
    graph = build_function_graph(dependencies)

    target_nodes = [
        node
        for node in graph["nodes"]
        if (
            node["file"].replace("\\", "/") == RELATIVE_FILE
            and node["qualified_name"] == "analyze_dependencies"
        )
    ]

    if len(target_nodes) != 1:
        raise RuntimeError(
            f"Expected exactly one target node, found {len(target_nodes)}."
        )

    target_node = target_nodes[0]
    print("EXPERIMENT:", EXPERIMENT_ID)
    print("TARGET NODE:", target_node["id"])
    print("PYTHON FILES:", len(file_sources))
    print("REVIEW PACKET:", PACKET_PATH.relative_to(ROOT))

    result = run_reviewable_mutation_experiment(
        repository_root=ROOT,
        file_sources=file_sources,
        relative_file=RELATIVE_FILE,
        old_text=OLD_TEXT,
        new_text=NEW_TEXT,
        repository_id=REPOSITORY_ID,
        experiment_id=EXPERIMENT_ID,
        target_node_id=target_node["id"],
        test_start_dir="tests",
        pattern="test*.py",
        timeout_seconds=120,
        review_packet_path=PACKET_PATH,
    )

    comparison = result["experiment"]["comparison"]
    print("\nEXPERIMENT COMPARISON:")
    print(json.dumps(comparison, indent=2))
    print(
        "SOURCE SNAPSHOT SHA256:",
        result["experiment"]["metadata"]["source_snapshot_sha256"],
    )
    print("REVIEW PACKET CREATED:", result["review_packet"] is not None)

    if result["review_packet"] is not None:
        candidates = {
            item["candidate_node_id"]: item
            for item in result["review_packet"]["candidates"]
        }
        candidate_id = (
            "dependency_analyzer.py::"
            "analyze_dependencies.matching_module_files::104"
        )
        candidate = candidates.get(candidate_id)
        print("APPROVED CANDIDATE PRESENT:", candidate is not None)
        if candidate is not None:
            print("APPROVED CANDIDATE BFS:", candidate["static_bfs_reachable"])
            print(
                "APPROVED CANDIDATE EXECUTED:",
                candidate["executed_by_newly_failing_test"],
            )


if __name__ == "__main__":
    main()
