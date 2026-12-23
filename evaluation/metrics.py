from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALUATION = ROOT / "evaluation"
RESULTS = EVALUATION / "results"


def read_jsonl(path: Path):
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def scores(expected, predicted):
    expected, predicted = set(expected), set(predicted)
    tp = len(expected & predicted)
    fp = len(predicted - expected)
    fn = len(expected - predicted)
    precision = tp / (tp + fp) if tp + fp else (1.0 if not expected and not predicted else 0.0)
    recall = tp / (tp + fn) if tp + fn else (1.0 if not expected and not predicted else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1, tp, fp, fn


def main():
    with (EVALUATION / "benchmark.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        cases = {row["case_id"]: row for row in csv.DictReader(handle)}

    approaches = {
        "static_ast": read_jsonl(RESULTS / "static_results.jsonl"),
        "llm_only": read_jsonl(RESULTS / "llm_results.jsonl"),
        "codelens_hybrid": read_jsonl(RESULTS / "codelens_results.jsonl"),
    }
    output_rows = []

    for approach, records in approaches.items():
        totals = {"tp": 0, "fp": 0, "fn": 0}
        evaluated = 0
        for record in records:
            case = cases.get(record.get("case_id"))
            if not case or case.get("review_status", "").strip().lower() != "verified":
                continue
            expected = [value.strip() for value in case.get("expected_callers", "").split(";") if value.strip()]
            predicted = record.get("predicted_callers")
            if not isinstance(predicted, list):
                continue
            _, _, _, tp, fp, fn = scores(expected, predicted)
            totals["tp"] += tp
            totals["fp"] += fp
            totals["fn"] += fn
            evaluated += 1

        tp, fp, fn = totals["tp"], totals["fp"], totals["fn"]
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        output_rows.append({
            "approach": approach, "verified_cases_evaluated": evaluated,
            "true_positives": tp, "false_positives": fp, "false_negatives": fn,
            "precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
        })

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / "comparison.csv"
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(output_rows[0]) if output_rows else ["approach"])
        writer.writeheader()
        writer.writerows(output_rows)
    print(f"Saved comparison to {out}")
    print("Only rows marked review_status=verified contribute to metrics.")


if __name__ == "__main__":
    main()
