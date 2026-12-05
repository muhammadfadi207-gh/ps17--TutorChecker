"""Interactive CLI for TutorChecker: delivers one hint tier at a time."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from agent.bkt_adapter import BKTAdapter
from agent.llm_client import LLMClient
from agent.orchestrator import run_tutor_checker
from reference_models.models import REFERENCE_MODELS

BASE_DIR = Path(__file__).resolve().parent.parent
CIRCUIT_BANK = BASE_DIR / "circuit_bank"


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _find_faulty_circuit(exercise_id: str) -> Path:
    faulty_dir = CIRCUIT_BANK / "faulty_circuits"
    exact = faulty_dir / f"{exercise_id}.json"
    if exact.exists():
        return exact
    matches = sorted(faulty_dir.glob(f"{exercise_id}*.json"))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"No faulty circuit found for {exercise_id} in {faulty_dir}")


def _deliver_hints_interactively(result: dict[str, Any]) -> None:
    """Print minimal failing case and reveal one hint tier at a time."""
    status = result["status"]
    if status == "PASS":
        print("PASS: Circuit passed all exhaustive tests.")
        return
    if status == "STRUCTURAL_ERROR":
        print("STRUCTURAL_ERROR:", result["tester_result"].get("errors"))
        return

    print(f"Status: {status} | Verdict: {result['final_verdict']}")
    print("Verified Minimal Failing Case:")
    print(json.dumps(result["minimal_failing_case"], indent=2, ensure_ascii=False))

    hints = result.get("hints")
    if not hints:
        print("\nSafe fallback: No LLM hints delivered; use the minimal failing case above.")
        return

    tiers = [
        (1, "Level 1 (Nudge)", hints.get("level_1_nudge")),
        (2, "Level 2 (Location)", hints.get("level_2_location")),
        (3, "Level 3 (Explanation)", hints.get("level_3_explanation")),
    ]
    start_level = int(result.get("adaptive_start_level", 1))
    idx = 1 if start_level >= 2 else 0

    while idx < len(tiers):
        level_num, label, text = tiers[idx]
        print(f"\n[{label}]: {text}")
        if idx == len(tiers) - 1:
            break
        try:
            user_input = input("\nPress Enter or type 'next' for the next hint (or 'q' to quit): ").strip().lower()
        except EOFError:
            break
        if user_input in ("q", "quit", "exit"):
            break
        if user_input in ("", "next", "n"):
            idx += 1
        else:
            print("Type 'next' or press Enter to continue, or 'q' to quit.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TutorChecker interactive CLI")
    parser.add_argument("--exercise", required=True, help="Exercise ID (e.g., C04)")
    parser.add_argument("--circuit", type=Path, default=None, help="Optional path to student circuit JSON")
    parser.add_argument("--student-id", default="default", help="Student ID for BKT tracking")
    parser.add_argument("--mock", action="store_true", help="Use deterministic offline mock LLM")
    parser.add_argument("--log-path", type=Path, default=None, help="Optional JSONL log file path")
    args = parser.parse_args(argv)

    ex_id = args.exercise.upper()
    if ex_id not in REFERENCE_MODELS:
        raise ValueError(f"Unknown exercise ID: {ex_id}")

    spec = _load_json(CIRCUIT_BANK / "specs" / f"{ex_id}.json")
    hand_design = _load_json(CIRCUIT_BANK / "hand_designs" / f"{ex_id}.json")
    circuit_path = args.circuit if args.circuit is not None else _find_faulty_circuit(ex_id)
    student_circuit = _load_json(circuit_path)
    ref_fn = REFERENCE_MODELS[ex_id]

    llm_client = LLMClient(provider="mock" if args.mock else None)
    bkt = BKTAdapter()

    result = run_tutor_checker(
        exercise_id=ex_id,
        student_circuit=student_circuit,
        spec=spec,
        hand_design=hand_design,
        ref_fn=ref_fn,
        llm_client=llm_client,
        student_id=args.student_id,
        log_path=args.log_path,
        bkt_adapter=bkt,
    )
    _deliver_hints_interactively(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
