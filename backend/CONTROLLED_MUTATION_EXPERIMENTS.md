# Controlled mutation experiments

## Safety

This harness copies the repository into temporary directories and applies one
explicit text replacement only to the mutant copy. It never edits the original
working tree. It skips common generated/dependency folders and rejects
symbolic links.

**This is not an operating-system security sandbox.** Python tests can execute
arbitrary code and may access the network, user files, credentials, or other
resources available to the current account. Run experiments only on trusted
repositories and tests. Use a disposable VM/container with restricted network
and filesystem permissions for untrusted projects.

## Current workflow

The controlled mutation runner:
1. Copies the repository to separate baseline and mutant temporary directories.
2. Applies one exact, unique text replacement to a Python file in the mutant.
3. Parses the changed file to reject syntax-invalid mutations.
4. Runs unittest discovery on the baseline and mutant copies with a timeout.
5. Compares failed/error test identifiers and reports newly failing tests.
6. Captures per-test function-call coverage for both runs.
7. Deletes both temporary copies when the experiment ends.

The runner uses only the Python standard library and does not change CodeLens
analysis endpoints or execute source during ordinary repository analysis.

## Run from the backend directory

```python
from controlled_mutation_runner import run_controlled_mutation

result = run_controlled_mutation(
    repository_root=r"C:\\path\\to\\trusted\\python-project",
    relative_file="pricing.py",
    old_text="return subtotal + tax",
    new_text="return subtotal - tax",
    test_start_dir="tests",
    timeout_seconds=120,
)

print(result["comparison"])
```

The old_text must occur exactly once. The mutation is deliberately explicit;
the first version does not generate mutations automatically.

## Interpreting labels

A passing baseline is required. If the baseline fails, the experiment is
invalid. A mutant-induced failure is repository-level evidence that the
mutation changed an observed test outcome.

Do not automatically assign that failure to every function on a static path,
or to any arbitrary candidate function. A passing mutant does not prove no
impact because test coverage may be incomplete. Keep candidate labels unknown
until a defensible review or observation protocol supports a decision.

## Per-test function execution coverage

Each baseline and mutant test run uses Python's built-in tracing API. For each
unittest test ID, it records project function calls as stable identifiers:

    relative_file.py::qualified_function_name::definition_line

The result includes baseline and mutant per-test execution maps and a shortlist
of functions executed by newly failing tests. This shortlist is not causal
attribution: a test may execute many functions, and only some may contribute
to the failure. The tracer captures Python function calls, not line or branch
coverage; it may not capture native extension internals, subprocess activity,
or code executed in other processes. Pytest-specific collection and fixtures
are not supported by this runner yet.

## Human-reviewed attribution pipeline

The `attribution_review.py` module creates a review packet after a valid
mutant-induced regression. It includes every non-target function in the graph,
including candidates outside the BFS-reachable set. It marks which candidates
were executed by newly failing tests but leaves every candidate label pending.

A reviewer can adjudicate one candidate at a time:
- Positive (1): requires an explicit reviewer, rationale, and evidence.
- Negative (0): additionally requires a documented negative-observation
  protocol. Absence from execution coverage alone is not a negative label.
- Unknown: leave the candidate pending; do not create a labeled training row.

Adjudicated rows are emitted through the existing `build_pair_example`
dataset schema with `label_source="manual_review"`. Review packets are
experiment artifacts; preserve them alongside dataset JSONL and record the
repository revision and mutation details in the experiment log.

Example:

```python
from attribution_review import build_attribution_review, adjudicate_candidate
from impact_dataset import append_examples_jsonl

packet = build_attribution_review(
    experiment_result, "repo-id", "mutation-001", graph, target_node_id
)
row = adjudicate_candidate(
    packet, graph, feature_result, candidate_node_id,
    impact_label=1,
    reviewer="reviewer-id",
    rationale="Explain the reviewed causal connection.",
    evidence={"failed_test": "tests.test_checkout.TestCheckout.test_total"},
)
append_examples_jsonl("data/impact_dataset.jsonl", [row])
```

This pipeline does not infer candidate labels, and it does not claim that
execution coverage proves causality.
