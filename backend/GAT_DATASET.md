# CodeLens GAT dataset collection (schema v1.0)

## Purpose

The dataset stores one row per **changed target function / candidate function**
pair. It is separate from static impact analysis and does not change BFS,
dependency resolution, or the GAT model.

## Label semantics

- \`impact_label = 1\`: observed evidence supports that the candidate was
  behaviorally affected by the target change.
- \`impact_label = 0\`: a defined experiment/observation supports no observed
  impact for this candidate.
- \`impact_label = null\`: unknown or not yet evaluated. Unknown is not negative.
- \`risk_label = 0/1/2\`: low/medium/high only after adopting and documenting a
  consistent risk rubric. Otherwise keep it null.

Known labels require a \`label_source\` and non-empty \`evidence\`.
Accepted sources are \`controlled_mutation\`, \`test_execution\`,
\`historical_commit\`, and \`manual_review\`.

## Candidate generation

\`build_unlabeled_candidate_examples\` creates a pair for every other function
in the repository graph, not only BFS-reachable callers. This is necessary if
the model is expected to discover candidates outside the static graph.

BFS reachability is recorded as \`baseline.bfs_reachable\` for baseline
comparison only. It is never copied into \`impact_label\`.

## Example collection workflow

1. Analyze a repository with the existing dependency analyzer.
2. Build its function graph with \`build_function_graph\`.
3. Extract features with \`extract_node_features\`.
4. Generate unknown candidate pairs for a chosen target.
5. Run a controlled mutation or compare a well-documented historical change.
6. Add labels only for candidates with defensible evidence. Leave unobserved
   candidates unknown.
7. Append validated records to a JSONL file outside the source repository when
   working with private or sensitive code.

Minimal Python usage (run from the backend directory):

\`\`\`python
from dependency_analyzer import analyze_dependencies
from graph_builder import build_function_graph
from feature_extractor import extract_node_features
from impact_dataset import (
    build_unlabeled_candidate_examples,
    append_examples_jsonl,
)

sources = {"sample.py": "def target():\\n    return helper()\\n\\ndef helper():\\n    return 1\\n"}
dependencies = analyze_dependencies(sources)
graph = build_function_graph(dependencies)
features = extract_node_features(graph, sources)

target = next(node["id"] for node in graph["nodes"] if node["name"] == "target")
examples = build_unlabeled_candidate_examples(
    "sample-repository", graph, features, target, experiment_id="trial-001"
)
append_examples_jsonl("data/impact_pairs.jsonl", examples)
\`\`\`

The generated rows are **unlabeled**. They are collection candidates, not
training data until labels are added from observed evidence.

## Split and leakage prevention

Use \`split_group\` (repository identifier) for train/validation/test grouping.
Do not randomly split pair rows from the same repository across all splits.
For historical commits, also consider a temporal split within repositories.

## Current limitations

- This module does not run tests, mutate source code, or infer behavioral
  impact automatically.
- A passing test suite alone does not prove every unexecuted candidate is
  unaffected. Negative labels need a documented observation/coverage rule.
- Risk labels need a versioned rubric before risk-head training.
- Normalize feature values using statistics fitted on the training split only.
