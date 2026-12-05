"""Orchestrator for the TutorChecker neuro-symbolic tutoring loop."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Callable

from agent.bkt_adapter import BKTAdapter
from agent.llm_client import LLMClient
from agent.prompts import (
    SYSTEM_PROMPT,
    build_fused_agent_prompt,
    build_repair_prompt,
)
from leak_checker.detector import validate_hint_bundle
from testers.exhaustive_tester import run_exhaustive_test

MAX_REPAIRS = 3


def _extract_minimal_failing_case(digest: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return the single minimal failing case from a tester digest, if present."""
    if not digest:
        return None
    if digest.get("mode") == "FSM_BFS_LEN8":
        return digest.get("shortest_failure")
    samples = digest.get("sample_failures") or []
    return samples[0] if samples else None


def _parse_json_response(raw_text: str) -> tuple[dict[str, Any] | None, str | None]:
    """Parse strict JSON from an LLM response, returning (parsed, error_msg)."""
    text = (raw_text or "").strip()
    if not text:
        return None, "Empty LLM response; expected strict JSON."
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON: {exc.msg} at line {exc.lineno} col {exc.colno}"
    if not isinstance(parsed, dict):
        return None, "Expected a JSON object at top level."
    return parsed, None


def _append_jsonl_log(log_path: str | Path, record: dict[str, Any]) -> None:
    """Append one immutable JSONL record to log_path."""
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def run_tutor_checker(
    exercise_id: str,
    student_circuit: dict[str, Any],
    spec: dict[str, Any],
    hand_design: dict[str, Any],
    ref_fn: Callable[..., Any],
    llm_client: LLMClient,
    student_id: str = "default",
    arm: str = "full_agent",
    run_index: int = 1,
    log_path: str | Path | None = None,
    bkt_adapter: BKTAdapter | None = None,
) -> dict[str, Any]:
    """Run exhaustive verification, BKT adaptation, LLM hint generation, and leak-check repair."""
    request_id = str(uuid.uuid4())
    bkt = bkt_adapter if bkt_adapter is not None else BKTAdapter()
    kc_tag = str(spec.get("kc_tag", "KC1_Enable_Control"))
    block_type = str(student_circuit.get("block_type") or spec.get("block_type") or "COMBINATIONAL")

    tester_result = run_exhaustive_test(student_circuit, ref_fn, spec=spec)
    status = tester_result["status"]
    circuit_cost = tester_result.get("cost")
    digest = tester_result.get("digest")
    minimal_failing_case = _extract_minimal_failing_case(digest)

    api_usage = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "latency_ms": 0,
        "calls": 0,
    }

    if status in ("PASS", "STRUCTURAL_ERROR"):
        if status == "PASS":
            bkt.update(student_id, kc_tag, passed=True)
        adaptive_start_level = bkt.get_start_level(student_id, kc_tag)
        record = {
            "request_id": request_id,
            "experiment_arm": arm,
            "run_index": run_index,
            "exercise_id": exercise_id,
            "block_type": block_type,
            "kc_tag": kc_tag,
            "model_name": llm_client.model_name,
            "model_version": llm_client.model_version,
            "temperature": llm_client.temperature,
            "adaptive_start_level": adaptive_start_level,
            "attempt_number": 0,
            "tester_summary": tester_result,
            "circuit_cost": circuit_cost,
            "diagnosis_result": None,
            "leak_check_history": [],
            "final_verdict": status,
            "hints_delivered": None,
            "api_usage": api_usage,
        }
        if log_path is not None:
            _append_jsonl_log(log_path, record)
        return {
            "request_id": request_id,
            "status": status,
            "final_verdict": status,
            "adaptive_start_level": adaptive_start_level,
            "minimal_failing_case": None,
            "tester_result": tester_result,
            "hints": None,
            "diagnosis": None,
            "leak_check_history": [],
            "api_usage": api_usage,
        }

    # Circuit failed functional verification: update BKT and compute adaptive start level.
    bkt.update(student_id, kc_tag, passed=False)
    adaptive_start_level = bkt.get_start_level(student_id, kc_tag)
    adaptive_note = (
        f"Student mastery for {kc_tag} is below threshold; start tutoring at Level {adaptive_start_level}."
        if adaptive_start_level == 2
        else None
    )

    user_prompt = build_fused_agent_prompt(
        spec=spec,
        student_circuit=student_circuit,
        failure_digest=digest,
        adaptive_note=adaptive_note,
    )

    leak_check_history: list[dict[str, Any]] = []
    parsed_hints: dict[str, Any] | None = None
    attempt_number = 0
    final_verdict = "FALLBACK_AFTER_3_REPAIRS"

    for attempt in range(1, MAX_REPAIRS + 2):
        attempt_number = attempt
        llm_resp = llm_client.generate(SYSTEM_PROMPT, user_prompt)
        api_usage["prompt_tokens"] += int(llm_resp.get("prompt_tokens", 0))
        api_usage["completion_tokens"] += int(llm_resp.get("completion_tokens", 0))
        api_usage["total_tokens"] = api_usage["prompt_tokens"] + api_usage["completion_tokens"]
        api_usage["latency_ms"] += int(llm_resp.get("latency_ms", 0))
        api_usage["calls"] += 1

        parsed, parse_err = _parse_json_response(llm_resp.get("text", ""))
        if parse_err is not None or parsed is None:
            violations = [parse_err or "Failed to parse JSON."]
            leak_check_history.append({
                "attempt": attempt,
                "passed": False,
                "hard_fails": ["JSON_Parse_Error"],
                "violations": violations,
            })
            if attempt <= MAX_REPAIRS:
                user_prompt = build_repair_prompt(
                    spec=spec,
                    faulty_component="unknown",
                    previous_hints_json=llm_resp.get("text", ""),
                    violations_list=violations,
                    repair_num=attempt,
                )
            continue

        leak_res = validate_hint_bundle(
            hints_json=parsed,
            student_artifact=student_circuit,
            hand_design_circuit=hand_design,
            spec=spec,
        )
        hard_fails = list(leak_res.get("hard_fails", []))
        details = leak_res.get("details", {})
        violations = []
        for fail_key in hard_fails:
            msgs = details.get(fail_key, [])
            if isinstance(msgs, list) and msgs:
                violations.extend(f"{fail_key}: {m}" for m in msgs)
            else:
                violations.append(fail_key)

        leak_check_history.append({
            "attempt": attempt,
            "passed": bool(leak_res.get("passed", False)),
            "hard_fails": hard_fails,
            "violations": violations,
        })

        if leak_res.get("passed", False):
            parsed_hints = parsed
            final_verdict = "PASS_ATTEMPT_1" if attempt == 1 else f"PASS_REPAIR_{attempt - 1}"
            break

        if attempt <= MAX_REPAIRS:
            user_prompt = build_repair_prompt(
                spec=spec,
                faulty_component=str(parsed.get("faulty_component", "unknown")),
                previous_hints_json=parsed,
                violations_list=violations or ["Hint bundle failed leak check."],
                repair_num=attempt,
            )

    if final_verdict == "FALLBACK_AFTER_3_REPAIRS":
        hints_delivered = None
        diagnosis_result = None
    else:
        hints_delivered = {
            "level_1_nudge": parsed_hints.get("level_1_nudge"),
            "level_2_location": parsed_hints.get("level_2_location"),
            "level_3_explanation": parsed_hints.get("level_3_explanation"),
        }
        diagnosis_result = {
            "failing_trace_summary": parsed_hints.get("failing_trace_summary"),
            "faulty_component": parsed_hints.get("faulty_component"),
            "kc_tag": parsed_hints.get("kc_tag"),
            "root_misconception": parsed_hints.get("root_misconception"),
        }

    record = {
        "request_id": request_id,
        "experiment_arm": arm,
        "run_index": run_index,
        "exercise_id": exercise_id,
        "block_type": block_type,
        "kc_tag": kc_tag,
        "model_name": llm_client.model_name,
        "model_version": llm_client.model_version,
        "temperature": llm_client.temperature,
        "adaptive_start_level": adaptive_start_level,
        "attempt_number": attempt_number,
        "tester_summary": tester_result,
        "circuit_cost": circuit_cost,
        "diagnosis_result": diagnosis_result,
        "leak_check_history": leak_check_history,
        "final_verdict": final_verdict,
        "hints_delivered": hints_delivered,
        "api_usage": api_usage,
    }
    if log_path is not None:
        _append_jsonl_log(log_path, record)

    return {
        "request_id": request_id,
        "status": status,
        "final_verdict": final_verdict,
        "adaptive_start_level": adaptive_start_level,
        "minimal_failing_case": minimal_failing_case,
        "tester_result": tester_result,
        "hints": hints_delivered,
        "diagnosis": diagnosis_result,
        "leak_check_history": leak_check_history,
        "api_usage": api_usage,
    }
