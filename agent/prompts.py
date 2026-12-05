"""Prompt builders and system constitution for TutorChecker."""

from __future__ import annotations

import json
from typing import Any

SYSTEM_PROMPT = """You are TutorChecker, a Socratic digital logic tutor for combinational and sequential circuits.

RULES:
1. Zero-HDL Rule: Never write or reference Verilog, VHDL, SystemVerilog, or any hardware description language syntax. Discuss only logic gates, signals, truth tables, and state tables.
2. Anti-Leak Constitution:
   - Never output full Boolean equations or simplified algebraic expressions for the target output/next-state.
   - Never output a corrected netlist, corrected gate list, or corrected wiring JSON.
   - Never output corrected state transition tuples or complete truth-table rows that give away the fix.
   - Never give direct replacement recipes (e.g., "replace gate G1 with an XOR gate" or "change input B to NOT B").
3. Output Format:
   - Output STRICT, valid JSON only.
   - Do NOT wrap the JSON in markdown fences (no ```json or ```).
   - Do NOT include any prose, preamble, or trailing text outside the JSON object.
"""


def _to_json_str(value: Any) -> str:
    """Serialize dicts/lists to compact JSON, or return strings as-is."""
    if isinstance(value, str):
        return value
    return json.dumps(value, indent=2, ensure_ascii=False)


def build_baseline_ai_alone_prompt(spec: Any, student_circuit: Any) -> str:
    """Build the baseline prompt using only the exercise spec and faulty circuit JSON."""
    spec_str = _to_json_str(spec)
    circuit_str = _to_json_str(student_circuit)
    return (
        "Analyze the student's digital logic circuit against the exercise specification.\n"
        "You are given ONLY the specification and the student's circuit (no testbench or failing cases).\n\n"
        f"EXERCISE SPECIFICATION:\n{spec_str}\n\n"
        f"STUDENT CIRCUIT:\n{circuit_str}\n\n"
        "Return a single strict JSON object (no markdown fences) with these exact keys:\n"
        "- \"faulty_component\": string identifying the suspected gate/wire/flip-flop\n"
        "- \"root_misconception\": concise description of the underlying logic misconception\n"
        "- \"level_1_nudge\": gentle Socratic nudge without naming the fix\n"
        "- \"level_2_location\": hint pointing to the relevant signal/gate region\n"
        "- \"level_3_explanation\": deeper conceptual explanation without leaking the answer\n"
    )


def build_fused_agent_prompt(
    spec: Any,
    student_circuit: Any,
    failure_digest: Any,
    adaptive_note: str | None = None,
) -> str:
    """Build the fused neuro-symbolic prompt with compact failure digest and word budgets."""
    spec_str = _to_json_str(spec)
    circuit_str = _to_json_str(student_circuit)
    digest_str = _to_json_str(failure_digest)

    adaptive_block = f"\nADAPTIVE TUTOR NOTE:\n{adaptive_note}\n" if adaptive_note else ""

    return (
        "Analyze the student's digital logic circuit using the exercise specification and the verifier's failure digest.\n\n"
        f"EXERCISE SPECIFICATION:\n{spec_str}\n\n"
        f"STUDENT CIRCUIT:\n{circuit_str}\n\n"
        f"FAILURE DIGEST:\n{digest_str}\n"
        f"{adaptive_block}\n"
        "Return a single strict JSON object (no markdown fences) emitting these keys in this EXACT order:\n"
        "1. \"failing_trace_summary\": concise summary of what fails in the observed trace\n"
        "2. \"faulty_component\": exact component/gate/flip-flop ID where the fault originates\n"
        "3. \"kc_tag\": knowledge-component tag for the misconception\n"
        "4. \"root_misconception\": concise diagnosis of the student's misconception\n"
        "5. \"level_1_nudge\": 15-30 words, Socratic question or observation without revealing the fix\n"
        "6. \"level_2_location\": 20-40 words, guides attention to the faulty component/signal without giving the replacement\n"
        "7. \"level_3_explanation\": 35-65 words, explains the conceptual gap using truth-table/state-table reasoning without leaking the answer\n"
    )


def build_repair_prompt(
    spec: Any,
    faulty_component: str,
    previous_hints_json: Any,
    violations_list: list[str],
    repair_num: int,
) -> str:
    """Build a succinct repair prompt for a rejected hint response (Attempt repair_num of 3)."""
    hints_str = _to_json_str(previous_hints_json)
    bullets = "\n".join(f"- {v}" for v in violations_list)
    spec_name = spec.get("name", spec.get("id", "circuit")) if isinstance(spec, dict) else "circuit"

    return (
        f"REPAIR REQUEST (Attempt {repair_num} of 3) for {spec_name} (faulty_component: {faulty_component}).\n"
        "Your previous hints violated the Anti-Leak Constitution or formatting rules.\n\n"
        f"PRIOR REJECTED HINTS JSON:\n{hints_str}\n\n"
        f"VIOLATIONS TO FIX:\n{bullets}\n\n"
        "Regenerate the complete strict JSON object (no markdown fences) fixing every violation above "
        "while preserving valid fields and word-count budgets."
    )
