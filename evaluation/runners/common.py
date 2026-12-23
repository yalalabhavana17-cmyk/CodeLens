from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVALUATION = ROOT / "evaluation"
REPOSITORIES = EVALUATION / "repositories"
RESULTS = EVALUATION / "results"
BACKEND = ROOT / "backend"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def load_cases():
    with (EVALUATION / "benchmark.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_sources(repository: str, max_files: int = 500, max_total_chars: int = 1_500_000):
    repo_path = REPOSITORIES / repository
    if not repo_path.is_dir():
        raise FileNotFoundError(f"Repository folder not found: {repo_path}")

    ignored = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist", ".tox"}
    sources = {}
    total_chars = 0

    for path in sorted(repo_path.rglob("*.py")):
        relative = path.relative_to(repo_path)
        if any(part in ignored for part in relative.parts):
            continue
        if len(sources) >= max_files:
            break
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if total_chars + len(content) > max_total_chars:
            remaining = max_total_chars - total_chars
            if remaining > 0:
                sources[relative.as_posix()] = content[:remaining]
            break
        sources[relative.as_posix()] = content
        total_chars += len(content)

    if not sources:
        raise ValueError(f"No readable Python files found under {repo_path}")
    return sources


def ensure_results():
    RESULTS.mkdir(parents=True, exist_ok=True)


def write_jsonl(filename: str, rows):
    ensure_results()
    path = RESULTS / filename
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def target_rows():
    for row in load_cases():
        if row.get("target_function", "").strip():
            yield row
