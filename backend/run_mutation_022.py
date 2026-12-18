"""M-022 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-022", "graph_builder.py", "build_function_graph",
        "            module_level_calls += 1\\n", "            module_level_calls += 0\\n",
    )
