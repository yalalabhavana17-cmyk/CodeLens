"""M-021 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-021", "feature_extractor.py", "_FunctionBodyMetrics.visit_Return",
        "        self.return_count += 1\\n", "        self.return_count += 0\\n",
    )
