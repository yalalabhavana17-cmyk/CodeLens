"""M-030 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-030", "impact_dataset.py", "validate_example",
        "    if (impact_label is not None or risk_label is not None):\n",
        "    if (impact_label is not None and risk_label is not None):\n",
    )
