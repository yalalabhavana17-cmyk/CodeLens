"""M-020 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-020",
        "feature_extractor.py",
        "_FunctionBodyMetrics.visit_If",
        "    def visit_If(self, node):\n        self.complexity += 1\n        self.generic_visit(node)\n",
        "    def visit_If(self, node):\n        self.complexity += 2\n        self.generic_visit(node)\n",
    )
