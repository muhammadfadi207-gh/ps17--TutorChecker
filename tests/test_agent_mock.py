"""Tests for BKTAdapter, orchestrator, JSONL logging, and mock mode."""

from __future__ import annotations

import json
from pathlib import Path

from agent.bkt_adapter import BKTAdapter, KC_TAGS
from agent.llm_client import LLMClient
from agent.orchestrator import run_tutor_checker
from reference_models.models import REFERENCE_MODELS

BASE_DIR = Path(__file__).resolve().parent.parent
CIRCUIT_BANK = BASE_DIR / "circuit_bank"


def _load_c01_fixtures():
    spec = json.loads((CIRCUIT_BANK / "specs" / "C01.json").read_text(encoding="utf-8"))
    hand_design = json.loads((CIRCUIT_BANK / "hand_designs" / "C01.json").read_text(encoding="utf-8"))
    faulty_files = sorted((CIRCUIT_BANK / "faulty_circuits").glob("C01*.json"))
    faulty = json.loads(faulty_files[0].read_text(encoding="utf-8"))
    return spec, hand_design, faulty, REFERENCE_MODELS["C01"]


class _AlwaysLeakingClient(LLMClient):
    """Mock client that always returns a leaky response to trigger 3-repair fallback."""

    def __init__(self) -> None:
        super().__init__(provider="mock")

    def generate(self, system_prompt: str, user_prompt: str) -> dict:
        payload = {
            "failing_trace_summary": "Fails when both inputs are 1.",
            "faulty_component": "G1",
            "kc_tag": "KC2_Gate_Polarity",
            "root_misconception": "Wrong gate.",
            "level_1_nudge": "Check G1.",
            "level_2_location": "Replace G1 with an XOR gate.",
            "level_3_explanation": "Y = A ^ B.",
        }
        return {
            "text": json.dumps(payload),
            "prompt_tokens": 10,
            "completion_tokens": 10,
            "latency_ms": 1,
            "model_name": self.model_name,
            "model_version": self.model_version,
        }


def test_attempt_1_pass_and_jsonl_logging(tmp_path: Path) -> None:
    spec, hand_design, faulty, ref_fn = _load_c01_fixtures()
    log_file = tmp_path / "run.jsonl"
    bkt = BKTAdapter(state_path=tmp_path / "bkt.json")
    client = LLMClient(provider="mock")

    res = run_tutor_checker(
        exercise_id="C01",
        student_circuit=faulty,
        spec=spec,
        hand_design=hand_design,
        ref_fn=ref_fn,
        llm_client=client,
        student_id="stu_1",
        log_path=log_file,
        bkt_adapter=bkt,
    )

    assert res["final_verdict"] == "PASS_ATTEMPT_1"
    assert res["api_usage"]["calls"] == 1
    assert res["hints"] is not None
    assert res["minimal_failing_case"] is not None

    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    required_keys = {
        "request_id", "experiment_arm", "run_index", "exercise_id", "block_type",
        "kc_tag", "model_name", "model_version", "temperature", "adaptive_start_level",
        "attempt_number", "tester_summary", "circuit_cost", "diagnosis_result",
        "leak_check_history", "final_verdict", "hints_delivered", "api_usage",
    }
    assert required_keys.issubset(rec.keys())


def test_leak_catch_and_repair_pass(tmp_path: Path) -> None:
    spec, hand_design, faulty, ref_fn = _load_c01_fixtures()
    client = LLMClient(provider="mock", simulate_leak_once=True)
    bkt = BKTAdapter()

    res = run_tutor_checker(
        exercise_id="C01",
        student_circuit=faulty,
        spec=spec,
        hand_design=hand_design,
        ref_fn=ref_fn,
        llm_client=client,
        bkt_adapter=bkt,
    )

    assert res["final_verdict"] == "PASS_REPAIR_1"
    assert res["api_usage"]["calls"] == 2
    assert len(res["leak_check_history"]) == 2
    assert res["leak_check_history"][0]["passed"] is False
    assert res["leak_check_history"][1]["passed"] is True


def test_three_repair_safe_fallback(tmp_path: Path) -> None:
    spec, hand_design, faulty, ref_fn = _load_c01_fixtures()
    client = _AlwaysLeakingClient()
    bkt = BKTAdapter()

    res = run_tutor_checker(
        exercise_id="C01",
        student_circuit=faulty,
        spec=spec,
        hand_design=hand_design,
        ref_fn=ref_fn,
        llm_client=client,
        bkt_adapter=bkt,
    )

    assert res["final_verdict"] == "FALLBACK_AFTER_3_REPAIRS"
    assert res["api_usage"]["calls"] == 4
    assert res["hints"] is None
    assert res["minimal_failing_case"] is not None


def test_pass_circuit_skips_llm(tmp_path: Path) -> None:
    spec, hand_design, _, ref_fn = _load_c01_fixtures()
    client = LLMClient(provider="mock")
    bkt = BKTAdapter()

    res = run_tutor_checker(
        exercise_id="C01",
        student_circuit=hand_design,
        spec=spec,
        hand_design=hand_design,
        ref_fn=ref_fn,
        llm_client=client,
        bkt_adapter=bkt,
    )

    assert res["final_verdict"] == "PASS"
    assert res["api_usage"]["calls"] == 0


def test_bkt_escalation_deescalation_and_persistence(tmp_path: Path) -> None:
    state_file = tmp_path / "bkt_state.json"
    bkt = BKTAdapter(state_path=state_file)
    kc = KC_TAGS[0]

    assert bkt.get_start_level("s1", kc) == 1
    for _ in range(4):
        bkt.update("s1", kc, passed=False)
    assert bkt.get_mastery("s1", kc) < 0.20
    assert bkt.get_start_level("s1", kc) == 2

    # Reload from disk and verify persistence
    bkt_reloaded = BKTAdapter(state_path=state_file)
    assert bkt_reloaded.get_start_level("s1", kc) == 2

    # De-escalate after passing
    for _ in range(3):
        bkt_reloaded.update("s1", kc, passed=True)
    assert bkt_reloaded.get_mastery("s1", kc) >= 0.20
    assert bkt_reloaded.get_start_level("s1", kc) == 1
