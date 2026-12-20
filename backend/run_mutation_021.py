"""M-021 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-021",
        "feature_extractor.py",
        "_FunctionBodyMetrics.visit_Return",
        "    def visit_Return(self, node):\n        self.return_count += 1\n        self.generic_visit(node)\n",
        "    def visit_Return(self, node):\n        self.return_count += 0\n        self.generic_visit(node)\n",
    )
