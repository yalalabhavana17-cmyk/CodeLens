from __future__ import annotations

import json
import time

from common import load_sources, target_rows, write_jsonl
from agent import run_code_agent
from gemini_client import get_model_name


def main():
    results = []
    for case in target_rows():
        started = time.perf_counter()
        record = {"case_id": case["case_id"], "repository": case["repository"], "target_function": case["target_function"], "approach": "codelens_hybrid", "model": get_model_name("GEMINI_AGENT_MODEL")}
        try:
            sources = load_sources(case["repository"])
            request = (
                f"Analyze the change impact of {case['target_function']}. "
                "Return ONLY valid JSON with keys: target_found, predicted_callers "
                "(array of qualified function names), evidence (array of file/line/reason), "
                "and limitations. Use the static impact and retrieved source evidence "
                "provided by CodeLens tools. Do not invent evidence."
            )
            output = run_code_agent(sources, request)
            record["raw_response"] = output.get("agent_answer", "")
            record["tools_used"] = output.get("tools_used", [])
            record["performance"] = output.get("performance", {})
            try:
                parsed = json.loads(record["raw_response"])
                record["parsed_response"] = parsed
                record["predicted_callers"] = parsed.get("predicted_callers", [])
                record["parse_ok"] = True
            except (json.JSONDecodeError, TypeError):
                record["parse_ok"] = False
        except Exception as error:
            record["error"] = f"{type(error).__name__}: {error}"
        record["elapsed_seconds"] = round(time.perf_counter() - started, 4)
        results.append(record)
        print(f'{case["case_id"]}: {record.get("elapsed_seconds")}s')
    output = write_jsonl("codelens_results.jsonl", results)
    print(f"Saved {len(results)} records to {output}")


if __name__ == "__main__":
    main()
