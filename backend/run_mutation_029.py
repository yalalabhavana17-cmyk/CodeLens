"""M-029 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-029", "feature_extractor.py", "_metrics_for_function",
        "        metrics.visit(statement)\n", "        metrics.generic_visit(statement)\n",
    )
