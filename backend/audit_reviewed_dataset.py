"""Read-only audit for CodeLens controlled-mutation review artifacts.

Run from the backend directory:
    python audit_reviewed_dataset.py

The script validates the reviewed JSONL dataset and cross-checks labeled rows
against local review packets. It does not modify packets or dataset files.
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

from impact_dataset import load_examples_jsonl


ROOT = Path(__file__).resolve().parent
DATASET_PATH = ROOT / "data" / "impact_dataset" / "reviewed_examples.jsonl"
PACKET_DIR = ROOT / "data" / "review_packets"


def _row_key(row):
    return (
        row.get("experiment_id"),
        (row.get("target") or {}).get("node_id"),
        (row.get("candidate") or {}).get("node_id"),
    )


def _load_packets():
    # Multiple packet files for one experiment are expected when an original
    # packet is preserved alongside a reproduced/reviewed packet. Keep every
    # file and reconcile using the full target/candidate identity instead.
    packets = []
    if not PACKET_DIR.exists():
        return packets
    for path in sorted(PACKET_DIR.glob("*.json")):
        try:
            packet = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read review packet {path.name}: {exc}") from exc
        experiment_id = packet.get("experiment_id")
        if experiment_id:
            packets.append((path, packet))
    return packets


def main():
    if not DATASET_PATH.is_file():
        raise FileNotFoundError(
            f"Reviewed dataset not found: {DATASET_PATH}. "
            "Run this script from the CodeLens backend after completing reviews."
        )

    rows = load_examples_jsonl(DATASET_PATH, include_unknown=True)
    packets = _load_packets()

    print("CODELENS REVIEWED DATASET AUDIT")
    print("Dataset:", DATASET_PATH.relative_to(ROOT))
    print("Validated dataset rows:", len(rows))

    impact_counts = Counter(str(row.get("impact_label")) for row in rows)
    risk_counts = Counter(str(row.get("risk_label")) for row in rows)
    source_counts = Counter(str(row.get("label_source")) for row in rows)
    experiment_counts = Counter(str(row.get("experiment_id")) for row in rows)

    print("\nIMPACT LABEL COUNTS")
    for label in ("1", "0", "None"):
        print(f"  {label}: {impact_counts.get(label, 0)}")
    print("RISK LABEL COUNTS:", dict(sorted(risk_counts.items())))
    print("LABEL SOURCES:", dict(sorted(source_counts.items())))

    duplicate_counts = Counter(_row_key(row) for row in rows)
    duplicates = [key for key, count in duplicate_counts.items() if count > 1]
    print("\nDUPLICATE TARGET/CANDIDATE ROWS:", len(duplicates))
    for key in duplicates:
        print("  DUPLICATE:", key)

    missing_evidence = [
        _row_key(row) for row in rows
        if row.get("impact_label") is not None and not row.get("evidence")
    ]
    print("KNOWN LABELS WITHOUT EVIDENCE:", len(missing_evidence))

    print("\nROWS BY EXPERIMENT")
    for experiment_id, count in sorted(experiment_counts.items()):
        print(f"  {experiment_id}: {count}")

    packet_candidate_counts = Counter()
    packet_status_counts = Counter()
    packet_labeled = {}
    packet_label_conflicts = []
    packet_names_by_experiment = defaultdict(list)
    for path, packet in packets:
        experiment_id = packet.get("experiment_id")
        packet_names_by_experiment[experiment_id].append(path.name)
        candidates = packet.get("candidates", [])
        packet_candidate_counts[experiment_id] += len(candidates)
        for candidate in candidates:
            status = candidate.get("review_status", "missing")
            packet_status_counts[status] += 1
            if status == "adjudicated":
                key = (
                    experiment_id,
                    packet.get("target_node_id"),
                    candidate.get("candidate_node_id"),
                )
                label = candidate.get("impact_label")
                if key in packet_labeled and packet_labeled[key] != label:
                    packet_label_conflicts.append((key, packet_labeled[key], label))
                else:
                    packet_labeled[key] = label

    dataset_labeled = {
        _row_key(row): row.get("impact_label")
        for row in rows
        if row.get("impact_label") is not None
    }

    missing_from_packets = sorted(set(dataset_labeled) - set(packet_labeled))
    packet_without_dataset = sorted(set(packet_labeled) - set(dataset_labeled))
    label_mismatches = sorted(
        key for key in set(dataset_labeled) & set(packet_labeled)
        if dataset_labeled[key] != packet_labeled[key]
    )

    print("\nREVIEW PACKET SUMMARY")
    print("Packet files found:", len(packets))
    duplicate_packet_ids = {
        experiment_id: names
        for experiment_id, names in packet_names_by_experiment.items()
        if len(names) > 1
    }
    print("Experiments with multiple packet files:", len(duplicate_packet_ids))
    for experiment_id, names in sorted(duplicate_packet_ids.items()):
        print(f"  {experiment_id}: {', '.join(names)}")
    print("Total candidates across packet files:", sum(packet_candidate_counts.values()))
    print("Candidate review statuses:", dict(sorted(packet_status_counts.items())))
    print("Adjudicated packet candidates:", len(packet_labeled))

    print("\nPACKET / DATASET CONSISTENCY")
    print("Labeled dataset rows missing adjudicated packet entry:", len(missing_from_packets))
    for key in missing_from_packets:
        print("  MISSING PACKET ENTRY:", key)
    print("Adjudicated packet entries missing dataset row:", len(packet_without_dataset))
    for key in packet_without_dataset:
        print("  MISSING DATASET ROW:", key)
    print("Label mismatches:", len(label_mismatches))
    for key in label_mismatches:
        print("  LABEL MISMATCH:", key)
    print("Conflicting labels across packet files:", len(packet_label_conflicts))
    for conflict in packet_label_conflicts:
        print("  PACKET LABEL CONFLICT:", conflict)

    problems = (
        duplicates or missing_evidence or missing_from_packets
        or packet_without_dataset or label_mismatches or packet_label_conflicts
    )
    print("\nAUDIT RESULT:", "CHECK REQUIRED" if problems else "STRUCTURAL CHECKS PASSED")
    print(
        "Note: this is a structural consistency audit, not proof that a human "
        "label is scientifically correct or that the dataset is ready for training."
    )


if __name__ == "__main__":
    main()
