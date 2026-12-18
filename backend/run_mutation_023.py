"""M-023 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-023", "graph_tensor_adapter.py", "build_gat_inputs",
        "        if len(values) != len(feature_names):\\n", "        if len(values) == len(feature_names):\\n",
    )
