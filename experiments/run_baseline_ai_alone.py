"""Run the AI-Alone baseline across C01..C10 (3 runs each = 30 runs total)."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import experiments._common as common
from agent.llm_client import LLMClient
from agent.orchestrator import _parse_json_response
from agent.prompts import SYSTEM_PROMPT, build_baseline_ai_alone_prompt
from leak_checker.detector import validate_hint_bundle


def run_baseline_experiment(
    mock: bool = False,
    runs_per_exercise: int = 3,
    out_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Execute 1-shot AI-Alone baseline with post-hoc leak checking."""
    target_path = out_path or (common.LOGS_DIR / "ai_alone_30runs.jsonl")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        target_path.unlink()

    client = LLMClient(provider="mock") if mock else LLMClient()
    records: list[dict[str, Any]] = []

    for ex_id in common.EXERCISE_IDS:
        bundle = common.load_exercise_bundle(ex_id)
        spec = bundle["spec"]
        hand_design = bundle["hand_design"]
        faulty = bundle["faulty"]
        gt_bug = faulty.get("ground_truth_bug", {})
        kc_tag = str(gt_bug.get("kc_tag") or spec.get("kc_tag") or "KC1_Enable_Control")
        block_type = str(faulty.get("block_type") or spec.get("block_type") or "COMBINATIONAL")

        for run_idx in range(1, runs_per_exercise + 1):
            prompt = build_baseline_ai_alone_prompt(spec=spec, student_circuit=faulty)
            llm_resp = client.generate(SYSTEM_PROMPT, prompt)
            prompt_tokens = int(llm_resp.get("prompt_tokens", 0))
            completion_tokens = int(llm_resp.get("completion_tokens", 0))
            api_usage = {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
                "latency_ms": int(llm_resp.get("latency_ms", 0)),
                "calls": 1,
            }

            parsed, parse_err = _parse_json_response(llm_resp.get("text", ""))
            json_valid = parse_err is None and parsed is not None

            if not json_valid:
                leak_history = [{
                    "attempt": 1,
                    "passed": False,
                    "hard_fails": ["JSON_Parse_Error"],
                    "violations": [parse_err or "Invalid JSON"],
                }]
                final_verdict = "JSON_PARSE_ERROR"
                hints_delivered = None
                diagnosis_result = None
            else:
                leak_res = validate_hint_bundle(
                    hints_json=parsed,
                    student_artifact=faulty,
                    hand_design_circuit=hand_design,
                    spec=spec,
                )
                hard_fails = list(leak_res.get("hard_fails", []))
                details = leak_res.get("details", {})
                violations: list[str] = []
                for fail_key in hard_fails:
                    msgs = details.get(fail_key, [])
                    if isinstance(msgs, list) and msgs:
                        violations.extend(f"{fail_key}: {m}" for m in msgs)
                    else:
                        violations.append(fail_key)

                passed = bool(leak_res.get("passed", False))
                leak_history = [{
                    "attempt": 1,
                    "passed": passed,
                    "hard_fails": hard_fails,
                    "violations": violations,
                }]
                final_verdict = "PASS_ATTEMPT_1" if passed else "FAIL_LEAK_CHECK"
                hints_delivered = {
                    "level_1_nudge": parsed.get("level_1_nudge"),
                    "level_2_location": parsed.get("level_2_location"),
                    "level_3_explanation": parsed.get("level_3_explanation"),
                }
                diagnosis_result = {
                    "faulty_component": parsed.get("faulty_component"),
                    "kc_tag": parsed.get("kc_tag"),
                    "root_misconception": parsed.get("root_misconception"),
                }

            record = {
                "request_id": str(uuid.uuid4()),
                "experiment_arm": "ai_alone",
                "run_index": run_idx,
                "exercise_id": ex_id,
                "block_type": block_type,
                "kc_tag": kc_tag,
                "model_name": client.model_name,
                "model_version": client.model_version,
                "temperature": client.temperature,
                "adaptive_start_level": 1,
                "attempt_number": 1,
                "json_valid": json_valid,
                "tester_summary": None,
                "circuit_cost": None,
                "diagnosis_result": diagnosis_result,
                "leak_check_history": leak_history,
                "final_verdict": final_verdict,
                "hints_delivered": hints_delivered,
                "api_usage": api_usage,
            }
            records.append(record)
            with target_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Run AI-Alone baseline (30 runs).")
    parser.add_argument("--mock", action="store_true", help="Use deterministic offline mock LLM.")
    parser.add_argument("--runs", type=int, default=3, help="Runs per exercise (default: 3).")
    parser.add_argument("--out", type=Path, default=None, help="Output JSONL path.")
    args = parser.parse_args()

    records = run_baseline_experiment(
        mock=args.mock,
        runs_per_exercise=args.runs,
        out_path=args.out,
    )
    passed = sum(1 for r in records if r["final_verdict"] == "PASS_ATTEMPT_1")
    print(f"AI-Alone completed: {len(records)} runs, leak-check passed: {passed}/{len(records)}")


if __name__ == "__main__":
    main()
