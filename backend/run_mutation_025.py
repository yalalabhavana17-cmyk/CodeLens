"""M-025 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-025", "attribution_review.py", "_coverage_node_ids",
        "        normalized_name = qualified_name.replace(\".<locals>.\", \".\")\\n", "        normalized_name = qualified_name.replace(\".<locals>.\", \"\")\\n",
    )
