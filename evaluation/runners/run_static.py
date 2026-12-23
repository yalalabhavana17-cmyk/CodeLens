from __future__ import annotations

import time

from common import load_sources, target_rows, write_jsonl
from dependency_analyzer import analyze_dependencies
from impact_analyzer import analyze_change_impact


def main():
    results = []
    for case in target_rows():
        started = time.perf_counter()
        record = {"case_id": case["case_id"], "repository": case["repository"], "target_function": case["target_function"], "approach": "static_ast"}
        try:
            sources = load_sources(case["repository"])
            dependencies = analyze_dependencies(sources)
            report = analyze_change_impact(dependencies, case["target_function"].strip())
            record.update({
                "found": report.get("found", False),
                "predicted_callers": sorted({
                    item.get("qualified_name") or item.get("function", "")
                    for item in report.get("affected_components", [])
                    if item.get("function") != "<module>"
                }),
                "affected_components": report.get("affected_components", []),
                "unresolved_calls": report.get("unresolved_calls", []),
            })
        except Exception as error:
            record["error"] = f"{type(error).__name__}: {error}"
        record["elapsed_seconds"] = round(time.perf_counter() - started, 4)
        results.append(record)
        print(f'{case["case_id"]}: {record.get("elapsed_seconds")}s')
    output = write_jsonl("static_results.jsonl", results)
    print(f"Saved {len(results)} records to {output}")


if __name__ == "__main__":
    main()
