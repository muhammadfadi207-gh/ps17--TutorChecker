"""Run the Full TutorChecker Agent across C01..C10 (3 runs each = 30 runs total)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import experiments._common as common
from agent.bkt_adapter import BKTAdapter
from agent.llm_client import LLMClient
from agent.orchestrator import run_tutor_checker


def run_full_agent_experiment(
    mock: bool = False,
    runs_per_exercise: int = 3,
    out_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Execute the full neuro-symbolic TutorChecker pipeline for 30 independent runs."""
    target_path = out_path or (common.LOGS_DIR / "full_agent_30runs.jsonl")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        target_path.unlink()

    client = LLMClient(provider="mock") if mock else LLMClient()
    results: list[dict[str, Any]] = []

    for ex_id in common.EXERCISE_IDS:
        bundle = common.load_exercise_bundle(ex_id)
        for run_idx in range(1, runs_per_exercise + 1):
            bkt = BKTAdapter()
            res = run_tutor_checker(
                exercise_id=ex_id,
                student_circuit=bundle["faulty"],
                spec=bundle["spec"],
                hand_design=bundle["hand_design"],
                ref_fn=bundle["ref_fn"],
                llm_client=client,
                student_id=f"eval_{ex_id}_run{run_idx}",
                arm="full_agent",
                run_index=run_idx,
                log_path=target_path,
                bkt_adapter=bkt,
            )
            results.append(res)

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Full TutorChecker Agent (30 runs).")
    parser.add_argument("--mock", action="store_true", help="Use deterministic offline mock LLM.")
    parser.add_argument("--runs", type=int, default=3, help="Runs per exercise (default: 3).")
    parser.add_argument("--out", type=Path, default=None, help="Output JSONL path.")
    args = parser.parse_args()

    results = run_full_agent_experiment(
        mock=args.mock,
        runs_per_exercise=args.runs,
        out_path=args.out,
    )
    passed = sum(1 for r in results if str(r["final_verdict"]).startswith("PASS"))
    fallback = sum(1 for r in results if r["final_verdict"] == "FALLBACK_AFTER_3_REPAIRS")
    print(
        f"Full Agent completed: {len(results)} runs, "
        f"passed: {passed}/{len(results)}, safe fallback: {fallback}/{len(results)}"
    )


if __name__ == "__main__":
    main()
