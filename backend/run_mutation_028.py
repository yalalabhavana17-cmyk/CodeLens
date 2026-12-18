"""M-028 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-028", "gat_model.py", "CodeLensGATv2.encode",
        "            torch.any(edge_type >= self.EDGE_TYPE_COUNT)\\n", "            torch.any(edge_type > self.EDGE_TYPE_COUNT)\\n",
    )
