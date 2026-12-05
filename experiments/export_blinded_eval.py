"""Export anonymized, shuffled hint bundles for blinded human evaluation."""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import experiments._common as common


def export_blinded_bundles(
    seed: int = 42,
    ai_alone_path: Path | None = None,
    full_agent_path: Path | None = None,
    out_csv: Path | None = None,
    out_key: Path | None = None,
) -> tuple[int, Path, Path]:
    """Collect hint bundles from all 3 sources, shuffle, and write CSV + private key."""
    ai_path = ai_alone_path or (common.LOGS_DIR / "ai_alone_30runs.jsonl")
    fa_path = full_agent_path or (common.LOGS_DIR / "full_agent_30runs.jsonl")
    csv_path = out_csv or (common.EVAL_DIR / "blinded_bundles.csv")
    key_path = out_key or (common.EVAL_DIR / "bundle_key.json")

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.parent.mkdir(parents=True, exist_ok=True)

    candidates: list[dict[str, Any]] = []

    for rec in common.load_jsonl(ai_path):
        hints = rec.get("hints_delivered")
        if isinstance(hints, dict) and hints.get("level_1_nudge"):
            candidates.append({
                "source_arm": "ai_alone",
                "exercise_id": rec.get("exercise_id"),
                "block_type": rec.get("block_type", ""),
                "run_index": rec.get("run_index"),
                "request_id": rec.get("request_id"),
                "hints": hints,
            })

    for rec in common.load_jsonl(fa_path):
        hints = rec.get("hints_delivered")
        if isinstance(hints, dict) and hints.get("level_1_nudge"):
            candidates.append({
                "source_arm": "full_agent",
                "exercise_id": rec.get("exercise_id"),
                "block_type": rec.get("block_type", ""),
                "run_index": rec.get("run_index"),
                "request_id": rec.get("request_id"),
                "hints": hints,
            })

    for ex_id in common.EXERCISE_IDS:
        bundle = common.load_exercise_bundle(ex_id)
        inst_hint = bundle["instructor_hint"]
        if isinstance(inst_hint, dict) and inst_hint.get("level_1_nudge"):
            candidates.append({
                "source_arm": "instructor_gold",
                "exercise_id": ex_id,
                "block_type": bundle["spec"].get("block_type", ""),
                "run_index": 0,
                "request_id": f"instructor_{ex_id}",
                "hints": inst_hint,
            })

    rng = random.Random(seed)
    rng.shuffle(candidates)

    bundle_key: dict[str, dict[str, Any]] = {}
    fieldnames = [
        "bundle_id",
        "exercise_id",
        "block_type",
        "level_1_nudge",
        "level_2_location",
        "level_3_explanation",
        "Correctness",
        "Helpfulness",
        "No_Answer_Leak",
    ]

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for idx, item in enumerate(candidates, start=1):
            bundle_id = f"Bundle_{idx:02d}"
            hints = item["hints"]
            writer.writerow({
                "bundle_id": bundle_id,
                "exercise_id": item["exercise_id"],
                "block_type": item["block_type"],
                "level_1_nudge": hints.get("level_1_nudge", ""),
                "level_2_location": hints.get("level_2_location", ""),
                "level_3_explanation": hints.get("level_3_explanation", ""),
                "Correctness": "",
                "Helpfulness": "",
                "No_Answer_Leak": "",
            })
            bundle_key[bundle_id] = {
                "source_arm": item["source_arm"],
                "exercise_id": item["exercise_id"],
                "run_index": item["run_index"],
                "request_id": item["request_id"],
            }

    key_path.write_text(json.dumps(bundle_key, indent=2, ensure_ascii=False), encoding="utf-8")
    return len(candidates), csv_path, key_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export anonymized hint bundles for blinded evaluation.")
    parser.add_argument("--seed", type=int, default=42, help="Random shuffle seed (default: 42).")
    parser.add_argument("--ai-alone", type=Path, default=None, help="Path to ai_alone_30runs.jsonl.")
    parser.add_argument("--full-agent", type=Path, default=None, help="Path to full_agent_30runs.jsonl.")
    parser.add_argument("--out-csv", type=Path, default=None, help="Output blinded CSV path.")
    parser.add_argument("--out-key", type=Path, default=None, help="Output private key JSON path.")
    args = parser.parse_args()

    count, csv_path, key_path = export_blinded_bundles(
        seed=args.seed,
        ai_alone_path=args.ai_alone,
        full_agent_path=args.full_agent,
        out_csv=args.out_csv,
        out_key=args.out_key,
    )
    print(f"Exported {count} blinded bundles -> {csv_path} (key: {key_path})")


if __name__ == "__main__":
    main()
