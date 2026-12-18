"""M-024 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-024", "impact_dataset.py", "build_pair_example",
        "        edge.get(\"source\") == candidate_node_id\\n        and edge.get(\"target\") == target_node_id\\n", "        edge.get(\"source\") == target_node_id\\n        and edge.get(\"target\") == candidate_node_id\\n",
    )
