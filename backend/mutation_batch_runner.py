"""Shared launcher for Batch 3 controlled mutation experiments."""
import json
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from graph_builder import build_function_graph
from mutation_experiment_workflow import run_reviewable_mutation_experiment

ROOT = Path(__file__).resolve().parent
EXCLUDED_DIRECTORIES = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist", ".pytest_cache"}

def collect_python_sources():
    sources = {}
    for path in ROOT.rglob("*.py"):
        if any(part in EXCLUDED_DIRECTORIES for part in path.parts):
            continue
        sources[path.relative_to(ROOT).as_posix()] = path.read_text(encoding="utf-8")
    return sources

def run_mutation(experiment_id, relative_file, qualified_name, old_text, new_text):
    sources = collect_python_sources()
    if relative_file not in sources or sources[relative_file].count(old_text) != 1:
        raise RuntimeError(f"{experiment_id}: mutation source must occur exactly once.")
    graph = build_function_graph(analyze_dependencies(sources))
    matches = [
        node for node in graph["nodes"]
        if node["file"].replace(chr(92), "/") == relative_file
        and node["qualified_name"] == qualified_name
    ]
    if len(matches) != 1:
        raise RuntimeError(f"{experiment_id}: expected one target {qualified_name}; found {len(matches)}.")
    target = matches[0]
    packet_path = ROOT / f"data/review_packets/{experiment_id}.json"
    print("EXPERIMENT:", experiment_id)
    print("TARGET NODE:", target["id"])
    print("PYTHON FILES:", len(sources))
    print("REVIEW PACKET:", packet_path.relative_to(ROOT))
    result = run_reviewable_mutation_experiment(
        repository_root=ROOT, file_sources=sources, relative_file=relative_file,
        old_text=old_text, new_text=new_text, repository_id="codelens-local",
        experiment_id=experiment_id, target_node_id=target["id"],
        test_start_dir="tests", pattern="test*.py", timeout_seconds=120,
        review_packet_path=packet_path,
    )
    comparison = result["experiment"]["comparison"]
    print("\\nEXPERIMENT COMPARISON:")
    print(json.dumps(comparison, indent=2))
    print("SOURCE SNAPSHOT SHA256:", result["experiment"]["metadata"]["source_snapshot_sha256"])
    print("REVIEW PACKET CREATED:", result["review_packet"] is not None)
    if result["review_packet"] is not None:
        print("NEWLY FAILING TESTS:", result["review_packet"]["newly_failing_tests"])
        print("CANDIDATES:", len(result["review_packet"]["candidates"]))
