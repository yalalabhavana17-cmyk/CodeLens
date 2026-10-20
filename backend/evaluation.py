
import json
from pathlib import Path

from dependency_analyzer import analyze_dependencies
from impact_analyzer import analyze_change_impact


DATASET_PATH = Path(__file__).parent / "tests" / "impact_dataset.json"
OUTPUT_PATH = Path(__file__).parent / "evaluation_results.json"


def function_id(item):
    """Identify a function by file, name, and definition line."""
    return (
        item["file"],
        item["function"],
        int(item["definition_line"]),
    )


def calculate_metrics(expected, predicted):
    """Calculate precision, recall, and F1 from function ID sets."""
    tp = len(expected & predicted)
    fp = len(predicted - expected)
    fn = len(expected - predicted)

    precision = tp / (tp + fp) if tp + fp else (
        1.0 if not expected and not predicted else 0.0
    )
    recall = tp / (tp + fn) if tp + fn else (
        1.0 if not expected and not predicted else 0.0
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def calculate_resolution_coverage(dependencies):
    """
    Measure calls resolved by the static analyzer.

    This is raw coverage, not project-local-only coverage:
    external and dynamic calls may also be unresolved.
    """
    resolved = len(dependencies.get("function_calls", []))
    unresolved = len(dependencies.get("unresolved_calls", []))
    total = resolved + unresolved

    return {
        "resolved_calls": resolved,
        "unresolved_calls": unresolved,
        "total_recorded_calls": total,
        "resolution_coverage": resolved / total if total else None,
    }


def calculate_evidence_coverage(affected_components):
    """
    Measure predicted affected functions with traceable call-site evidence.

    A prediction counts as evidence-backed when it includes a caller name,
    source file, positive call-site line, and explanation reason.
    """
    total = len(affected_components)

    backed = sum(
        1
        for item in affected_components
        if item.get("function")
        and item.get("file")
        and isinstance(item.get("call_line"), int)
        and item["call_line"] > 0
        and item.get("reason")
    )

    return {
        "predicted_components": total,
        "components_with_call_site_evidence": backed,
        "evidence_coverage": backed / total if total else None,
    }


def evaluate_case(case):
    """Evaluate one labeled repository case."""
    dependencies = analyze_dependencies(case["files"])
    impact = analyze_change_impact(
        dependencies,
        case["target_function"],
    )

    expected = {
        function_id(item)
        for item in case["expected_affected"]
    }

    predicted = {
        function_id({
            "file": item["file"],
            "function": item["function"],
            "definition_line": item["definition_line"],
        })
        for item in impact.get("affected_components", [])
    }


    return {
        "case_id": case["case_id"],
        "target_function": case["target_function"],
        "found": impact.get("found", False),
        "expected_count": len(expected),
        "predicted_count": len(predicted),
        "metrics": calculate_metrics(expected, predicted),
        "resolution": calculate_resolution_coverage(dependencies),
        "evidence": calculate_evidence_coverage(
            impact.get("affected_components", [])
        ),
        "unresolved_call_details": dependencies.get(
            "unresolved_calls", []
        ),
        "missing_predictions": sorted(expected - predicted),
        "extra_predictions": sorted(predicted - expected),
    }



def calculate_aggregate_metrics(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else (
        1.0 if tp == 0 and fn == 0 else 0.0
    )
    recall = tp / (tp + fn) if tp + fn else (
        1.0 if tp == 0 and fp == 0 else 0.0
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def aggregate_coverage(case_results, section, numerator, denominator):
    """Aggregate coverage by counts rather than averaging case percentages."""
    total_numerator = sum(
        result[section][numerator] for result in case_results
    )
    total_denominator = sum(
        result[section][denominator] for result in case_results
    )

    return {
        numerator: total_numerator,
        denominator: total_denominator,
        "coverage": (
            total_numerator / total_denominator
            if total_denominator
            else None
        ),
    }


def main():
    with DATASET_PATH.open("r", encoding="utf-8") as file:
        dataset = json.load(file)

    case_results = []
    total_tp = total_fp = total_fn = 0

    for case in dataset["cases"]:
        result = evaluate_case(case)
        case_results.append(result)

        metrics = result["metrics"]
        total_tp += metrics["true_positives"]
        total_fp += metrics["false_positives"]
        total_fn += metrics["false_negatives"]

        print(f"\nCase: {result['case_id']}")
        print(f"Target: {result['target_function']}")
        print(f"Precision: {metrics['precision']:.3f}")
        print(f"Recall:    {metrics['recall']:.3f}")
        print(f"F1:        {metrics['f1']:.3f}")

        resolution = result["resolution"]
        coverage = resolution["resolution_coverage"]
        print(
            "Resolution coverage: "
            + (f"{coverage:.3f}" if coverage is not None else "N/A")
        )
        print(
            "Resolved/unresolved calls: "
            f"{resolution['resolved_calls']}/"
            f"{resolution['unresolved_calls']}"
        )

        evidence = result["evidence"]
        evidence_coverage = evidence["evidence_coverage"]
        print(
            "Evidence coverage: "
            + (
                f"{evidence_coverage:.3f}"
                if evidence_coverage is not None
                else "N/A (no predictions)"
            )
        )

        if result["missing_predictions"]:
            print("Missed expected functions:")
            for item in result["missing_predictions"]:
                print("  ", item)

        if result["extra_predictions"]:
            print("Unexpected predictions:")
            for item in result["extra_predictions"]:
                print("  ", item)

    aggregate_metrics = calculate_aggregate_metrics(
        total_tp, total_fp, total_fn
    )

    resolution_summary = aggregate_coverage(
        case_results,
        "resolution",
        "resolved_calls",
        "total_recorded_calls",
    )
    evidence_summary = aggregate_coverage(
        case_results,
        "evidence",
        "components_with_call_site_evidence",
        "predicted_components",
    )

    report = {
        "baseline": "static_dependency_analysis",
        "cases_evaluated": len(case_results),
        "aggregate_micro_metrics": aggregate_metrics,
        "aggregate_resolution_coverage": resolution_summary,
        "aggregate_evidence_coverage": evidence_summary,
        "case_results": case_results,
    }

    print("\n=== Aggregate micro-averaged results ===")
    print(f"Precision: {aggregate_metrics['precision']:.3f}")
    print(f"Recall:    {aggregate_metrics['recall']:.3f}")
    print(f"F1:        {aggregate_metrics['f1']:.3f}")

    resolution_value = resolution_summary["coverage"]
    evidence_value = evidence_summary["coverage"]

    print(
        "Resolution coverage: "
        + (
            f"{resolution_value:.3f}"
            if resolution_value is not None
            else "N/A"
        )
    )
    print(
        "Evidence coverage: "
        + (
            f"{evidence_value:.3f}"
            if evidence_value is not None
            else "N/A"
        )
    )

    OUTPUT_PATH.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )
    print(f"\nSaved report to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
