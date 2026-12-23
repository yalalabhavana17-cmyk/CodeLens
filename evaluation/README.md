# CodeLens Comparative Evaluation (Fast Pilot)

This folder contains a small, reproducible pilot comparing three approaches on the same Python change-impact cases:

1. **Static AST** — `dependency_analyzer.py` + `impact_analyzer.py`.
2. **LLM-only** — Gemini receives repository source and a target function, without CodeLens static-analysis or RAG evidence.
3. **CodeLens hybrid** — the existing `run_code_agent` workflow (static analysis + retrieval + Gemini agent).

GATv2 is intentionally excluded from this first pilot. Evaluate it separately after its prediction/training protocol is ready.

## Pilot size

Start with 3 repositories × 5 target functions = 15 cases. The suggested repositories are Flask, Requests, and Pydantic. These are candidates, not pre-verified benchmark datasets. Keep the exact commit SHA for every repository.

## 1. Prepare repositories (PowerShell)

Run from the repository root:

```powershell
New-Item -ItemType Directory -Force evaluation\repositories | Out-Null
git clone https://github.com/pallets/flask.git evaluation/repositories/flask
git clone https://github.com/psf/requests.git evaluation/repositories/requests
git clone https://github.com/pydantic/pydantic.git evaluation/repositories/pydantic
```

For reproducibility, record the checked-out commit for each:

```powershell
git -C evaluation/repositories/flask rev-parse HEAD
git -C evaluation/repositories/requests rev-parse HEAD
git -C evaluation/repositories/pydantic rev-parse HEAD
```

If download time is a concern, start with one repository and add the others later.

## 2. Choose 5 target functions per repository

Use functions with meaningful callers and identifiable changes. Fill `benchmark.csv` with:
- `case_id`: unique ID.
- `repository`: folder name under `evaluation/repositories`.
- `commit_sha`: exact commit SHA.
- `target_function`: exact function name; use `ClassName.method_name` for a method.
- `expected_callers`: semicolon-separated manually reviewed caller names. Leave blank until verified.
- `review_status`: use `verified` only after reviewing source and call relationships.

Do not treat an unexecuted or unresolved candidate as a negative label. A missing expected-caller list is not ground truth.

## 3. Install and configure

Use the same Python environment and dependencies as the backend:

```powershell
cd backend
pip install -r requirements.txt
cd ..
```

Set `GEMINI_API_KEY` in `backend/.env` (never commit the key). The LLM and hybrid runners use the existing `gemini_client.py` retry and error handling.

## 4. Run the approaches

From the repository root:

```powershell
python evaluation/runners/run_static.py
python evaluation/runners/run_llm.py
python evaluation/runners/run_codelens.py
python evaluation/metrics.py
```

Outputs are written to `evaluation/results/`. The runners skip rows without a target function or repository folder and record errors instead of silently fabricating results.

## 5. Ground truth and reporting

Before calculating metrics, manually verify each case using source code, call sites, and repository tests/history. Populate `expected_callers` only with reviewed labels. The metrics script excludes unverified cases.

Report precision, recall, F1, evidence accuracy (manual review), wall-clock time, and Gemini token/cost data when available. Keep static, LLM-only, and hybrid runs on the same target cases and repository snapshots.

## Important limitations

- This is a **pilot**, not a large-scale evaluation.
- Static call-graph reachability is not proof of runtime causality.
- Gemini outputs can vary; record model name, run date, and repeat count.
- LLM-only and hybrid outputs are prompted for structured JSON, but malformed responses are retained as raw text and marked as parse failures.
- Do not claim GATv2 improves impact prediction until it has a separate, leakage-controlled evaluation.
