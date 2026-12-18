"""M-019 controlled mutation experiment."""
from mutation_batch_runner import run_mutation

if __name__ == "__main__":
    run_mutation(
        "mutation-019",
        "impact_analyzer.py",
        "analyze_change_impact",
        '                    "direct_caller" if depth == 0\n',
        '                    "direct_caller" if depth != 0\n',
    )
