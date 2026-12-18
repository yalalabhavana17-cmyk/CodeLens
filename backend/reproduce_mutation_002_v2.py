"""Re-run Mutation-002 with the actual mutated nested helper as the target.

The previous reproduced run selected the enclosing function. This version
correctly selects matching_module_files itself, so caller reachability is
measured in the intended direction. It writes a separate v2 packet.
"""

import json
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from graph_builder import build_function_graph
from mutation_experiment_workflow import (
    run_reviewable_mutation_experiment,
)


ROOT = Path(__file__).resolve().parent

EXPERIMENT_ID = "mutation-002-reproduced-v2"
REPOSITORY_ID = "codelens-local"
RELATIVE_FILE = "dependency_analyzer.py"
PACKET_PATH = (
    ROOT / "data" / "review_packets" / "mutation-002-reproduced-v2.json"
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

TARGET_QUALIFIED_NAME = "analyze_dependencies.matching_module_files"
EXPECTED_CANDIDATE_ID = "dependency_analyzer.py::analyze_dependencies::6"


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
        raise RuntimeError("Expected mutation text must occur exactly once.")

    graph = build_function_graph(analyze_dependencies(file_sources))
    target_nodes = [
        node for node in graph["nodes"]
        if (
            node["file"].replace("\\", "/") == RELATIVE_FILE
            and node["qualified_name"] == TARGET_QUALIFIED_NAME
        )
    ]
    if len(target_nodes) != 1:
        raise RuntimeError(
            "Expected exactly one nested helper graph node; "
            f"found {len(target_nodes)}."
        )

    target_node = target_nodes[0]
    print("EXPERIMENT:", EXPERIMENT_ID)
    print("TARGET NODE:", target_node["id"])
    print("PYTHON FILES:", len(file_sources))
    print("EXPECTED CALLER CANDIDATE:", EXPECTED_CANDIDATE_ID)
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
        candidate = candidates.get(EXPECTED_CANDIDATE_ID)
        print("EXPECTED CALLER PRESENT:", candidate is not None)
        if candidate is not None:
            print("EXPECTED CALLER BFS:", candidate["static_bfs_reachable"])
            print(
                "EXPECTED CALLER EXECUTED:",
                candidate["executed_by_newly_failing_test"],
            )


if __name__ == "__main__":
    main()
