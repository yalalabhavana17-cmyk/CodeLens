"""Re-run Mutation-003 against the current committed working tree.

This creates a separate review packet and never overwrites the original
data/review_packets/mutation-003.json packet.
"""

import json
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from graph_builder import build_function_graph
from mutation_experiment_workflow import (
    run_reviewable_mutation_experiment,
)


ROOT = Path(__file__).resolve().parent

EXPERIMENT_ID = "mutation-003-reproduced"
REPOSITORY_ID = "codelens-local"
RELATIVE_FILE = "impact_analyzer.py"
PACKET_PATH = (
    ROOT / "data" / "review_packets" / "mutation-003-reproduced.json"
)

OLD_TEXT = (
    "            if caller is not None:\n"
    "                next_definition = {"
)

NEW_TEXT = (
    "            if caller is not None and depth < 0:\n"
    "                next_definition = {"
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
            and node["qualified_name"] == "analyze_change_impact"
        )
    ]

    if len(target_nodes) != 1:
        raise RuntimeError(
            f"Expected exactly one target node, found {len(target_nodes)}."
        )

    target_node = target_nodes[0]
    production_callers = [
        edge["target"]
        for edge in graph["reverse_edges"]
        if (
            edge["source"] == target_node["id"]
            and edge["target"].startswith(
                "agent.py::run_code_agent."
            )
        )
    ]

    if not production_callers:
        raise RuntimeError(
            "The graph does not contain the expected agent.py production caller."
        )

    print("EXPERIMENT:", EXPERIMENT_ID)
    print("TARGET NODE:", target_node["id"])
    print("PYTHON FILES:", len(file_sources))
    print("VERIFIED PRODUCTION CALLERS:")
    for caller in production_callers:
        print(" -", caller)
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
    print("SOURCE SNAPSHOT SHA256:", result["experiment"]["metadata"]["source_snapshot_sha256"])
    print("REVIEW PACKET CREATED:", result["review_packet"] is not None)

    if result["review_packet"] is not None:
        executed = [
            item for item in result["review_packet"]["candidates"]
            if item["executed_by_newly_failing_test"]
        ]
        print("EXECUTED PRODUCTION CANDIDATES:", len(executed))
        for item in executed:
            print(
                item["candidate"]["file"],
                "::",
                item["candidate"]["qualified_name"],
                "| BFS=",
                item["static_bfs_reachable"],
            )


if __name__ == "__main__":
    main()
