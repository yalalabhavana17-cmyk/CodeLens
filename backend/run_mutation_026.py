"""M-026 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-026", "dependency_analyzer.py", "analyze_dependencies",
        "                    if len(class_matches) == 1:\\n", "                    if len(class_matches) != 1:\\n",
    )
