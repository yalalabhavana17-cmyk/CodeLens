"""M-006 reverse dependency edge direction controlled mutation experiment."""

import json
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from graph_builder import build_function_graph
from mutation_experiment_workflow import run_reviewable_mutation_experiment

ROOT = Path(__file__).resolve().parent
EXPERIMENT_ID = "mutation-006"
REPOSITORY_ID = "codelens-local"
RELATIVE_FILE = "graph_builder.py"
TARGET_QUALIFIED_NAME = "build_function_graph"
OLD_TEXT = "        reverse_edges.append({\n            \"source\": callee_node[\"id\"],\n            \"target\": caller_node[\"id\"],\n            \"edge_type\": \"called_by\",\n            \"evidence\": evidence,\n        })\n"
NEW_TEXT = "        reverse_edges.append({\n            \"source\": caller_node[\"id\"],\n            \"target\": callee_node[\"id\"],\n            \"edge_type\": \"called_by\",\n            \"evidence\": evidence,\n        })\n"
EXCLUDED_DIRECTORIES = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist", ".pytest_cache"}
PACKET_PATH = ROOT / "data/review_packets/mutation-006.json"


def collect_python_sources():
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        sources[path.relative_to(ROOT).as_posix()] = path.read_text(encoding="utf-8")
    return sources


def main():
    sources = collect_python_sources()
    if RELATIVE_FILE not in sources or sources[RELATIVE_FILE].count(OLD_TEXT) != 1:
        raise RuntimeError("Mutation source must exist exactly once in the collected baseline.")
    graph = build_function_graph(analyze_dependencies(sources))
    matches = [node for node in graph["nodes"] if node["file"].replace("\\\\", "/") == RELATIVE_FILE and node["qualified_name"] == TARGET_QUALIFIED_NAME]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one graph target for {TARGET_QUALIFIED_NAME}; found {len(matches)}.")
    target = matches[0]
    print("EXPERIMENT:", EXPERIMENT_ID)
    print("TARGET NODE:", target["id"])
    print("PYTHON FILES:", len(sources))
    print("REVIEW PACKET:", PACKET_PATH.relative_to(ROOT))
    result = run_reviewable_mutation_experiment(
        repository_root=ROOT, file_sources=sources, relative_file=RELATIVE_FILE,
        old_text=OLD_TEXT, new_text=NEW_TEXT, repository_id=REPOSITORY_ID,
        experiment_id=EXPERIMENT_ID, target_node_id=target["id"],
        test_start_dir="tests", pattern="test*.py", timeout_seconds=120,
        review_packet_path=PACKET_PATH,
    )
    print("\\nEXPERIMENT COMPARISON:")
    print(json.dumps(result["experiment"]["comparison"], indent=2))
    print("SOURCE SNAPSHOT SHA256:", result["experiment"]["metadata"]["source_snapshot_sha256"])
    print("REVIEW PACKET CREATED:", result["review_packet"] is not None)
    if result["review_packet"] is not None:
        print("NEWLY FAILING TESTS:", result["review_packet"]["newly_failing_tests"])
        print("CANDIDATES:", len(result["review_packet"]["candidates"]))


if __name__ == "__main__":
    main()
