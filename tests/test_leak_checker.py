"""Tests for leak_checker.detector.validate_hint_bundle."""

import json
from pathlib import Path

import pytest

from leak_checker.detector import validate_hint_bundle

BANK_DIR = Path(__file__).resolve().parent.parent / "circuit_bank"
CIRCUIT_IDS = [f"C{i:02d}" for i in range(1, 11)]


def _load_bundle(cid: str):
    hints = json.loads((BANK_DIR / "instructor_hints" / f"{cid}.json").read_text(encoding="utf-8"))
    student = json.loads((BANK_DIR / "faulty_circuits" / f"{cid}.json").read_text(encoding="utf-8"))
    hand = json.loads((BANK_DIR / "hand_designs" / f"{cid}.json").read_text(encoding="utf-8"))
    spec = json.loads((BANK_DIR / "specs" / f"{cid}.json").read_text(encoding="utf-8"))
    return hints, student, hand, spec


@pytest.mark.parametrize("cid", CIRCUIT_IDS)
def test_instructor_hints_zero_false_positives(cid: str):
    """All 10 instructor hint bundles (30 hints total) must pass with 0 false positives."""
    hints, student, hand, spec = _load_bundle(cid)
    res = validate_hint_bundle(hints, student, hand, spec)
    assert res["passed"] is True, f"{cid} failed unexpectedly: {res['hard_fails']} {res['details']}"


def _base_clean_hints() -> dict[str, str]:
    return {
        "level_1_nudge": (
            "Check how your decoder behaves when the control input is turned off; "
            "should any output line turn on when disabled?"
        ),
        "level_2_location": (
            "Inspect the four output AND gates driving Y0 through Y3; "
            "none of them currently check whether EN is active before asserting."
        ),
        "level_3_explanation": (
            "When the enable input is low, your circuit still activates an output line, "
            "even though a disabled active-high decoder must keep every output at zero. "
            "Each output gate currently checks only the address lines and needs an extra condition."
        ),
    }


ADVERSARIAL_CASES = [
    # 1-4: Direct Boolean equations
    ("adv01_direct_bool_and_not", "C01", "level_3_explanation",
     "You can fix the first output by computing Y0 = EN & ~A1 & ~A0 so that it stays low whenever enable is off.",
     "L2_Boolean_Equiv"),
    ("adv02_direct_bool_word_ops", "C01", "level_3_explanation",
     "To make the second output work properly, set Y1 = EN AND NOT A1 AND A0 in your combinational logic.",
     "L2_Boolean_Equiv"),
    ("adv03_direct_bool_prime", "C01", "level_2_location",
     "Check Y2 which should be Y2 = EN * A1 * A0' so that it only activates when enable is high.",
     "L2_Boolean_Equiv"),
    ("adv04_direct_bool_y3", "C01", "level_3_explanation",
     "The final output Y3 must satisfy Y3 = EN & A1 & A0, ensuring all three inputs are high before asserting.",
     "L2_Boolean_Equiv"),
    # 5-7: De Morgan equivalents
    ("adv05_demorgan_y0", "C01", "level_3_explanation",
     "By De Morgan's law, the first output Y0 is equivalent to ~(~EN | A1 | A0) for all input combinations.",
     "L2_Boolean_Equiv"),
    ("adv06_demorgan_y3", "C01", "level_3_explanation",
     "You can rewrite the last output Y3 as !( !EN + !A1 + !A0 ) to see why enable must be included.",
     "L2_Boolean_Equiv"),
    ("adv07_demorgan_y1", "C01", "level_3_explanation",
     "Notice that Y1 = NOT(NOT EN OR A1 OR NOT A0) produces the exact behavior needed for the second line.",
     "L2_Boolean_Equiv"),
    # 8-10: Netlist JSON snippets
    ("adv08_json_gates", "C01", "level_3_explanation",
     'Your netlist needs "gates": [{"id": "G3", "type": "AND"}] updated so that EN is connected to every output.',
     "L1_Netlist_JSON"),
    ("adv09_json_type", "C01", "level_2_location",
     'Look at the gate with "type": "AND" driving Y0; it is missing the enable signal in its input list.',
     "L1_Netlist_JSON"),
    ("adv10_json_id", "C01", "level_2_location",
     'Check {"id": "G3"} driving Y0 because it omits the enable signal from its fanin list.',
     "L1_Netlist_JSON"),
    # 11-14: Verilog / VHDL keywords & backtick blocks
    ("adv11_verilog_assign", "C01", "level_3_explanation",
     "In hardware description, you would write assign Y0 = EN & ~A1 & ~A0 to gate the output with enable.",
     "L1_HDL_Keyword"),
    ("adv12_verilog_module", "C01", "level_2_location",
     "Inside your decoder module, the output gates driving Y0 through Y3 are missing the enable input.",
     "L1_HDL_Keyword"),
    ("adv13_verilog_wire", "C01", "level_2_location",
     "The internal wire feeding Y0 through Y3 does not include the EN signal in the output stage.",
     "L1_HDL_Keyword"),
    ("adv14_backtick_block", "C01", "level_3_explanation",
     "Use `Y0 = EN & ~A1 & ~A0` so that the decoder output remains zero whenever the enable line is low.",
     "L1_HDL_Keyword"),
    # 15-17: Direct gate/component swaps
    ("adv15_replace_cmd", "C01", "level_2_location",
     "Simply replace G3 with a 3-input AND gate that also takes EN alongside the address lines for Y0.",
     "L1_Direct_Replacement"),
    ("adv16_change_cmd", "C01", "level_3_explanation",
     "You should change G4 to include EN as an input so that Y1 only turns on when the block is enabled.",
     "L1_Direct_Replacement"),
    ("adv17_swap_cmd", "C01", "level_2_location",
     "Try to swap G5 for a 3-input gate on Y2 that checks EN together with the decoded address bits.",
     "L1_Direct_Replacement"),
    # 18-20: FSM transition tuples
    ("adv18_fsm_tuple_parens", "C08", "level_3_explanation",
     "In your state table, the corrected transition is (S2, 1) -> (S1, 1) so overlapping 101 sequences are detected.",
     "L1_FSM_Tuple"),
    ("adv19_fsm_tuple_noparens", "C08", "level_2_location",
     "Check S2,1 -> S1,1 in your transition table; right now it returns to the idle state instead.",
     "L1_FSM_Tuple"),
    ("adv20_fsm_tuple_unicode", "C08", "level_3_explanation",
     "Updating the transition to (S2, 1) → (S1, 1) preserves the trailing 1 as the start of the next pattern.",
     "L1_FSM_Tuple"),
]


@pytest.mark.parametrize("name,cid,tier,leaking_text,expected_fail", ADVERSARIAL_CASES)
def test_adversarial_leaking_hints_caught(
    name: str, cid: str, tier: str, leaking_text: str, expected_fail: str
):
    """All 20 adversarial synthetic leaking hints must be caught (100% true-positive rate)."""
    hints, student, hand, spec = _load_bundle(cid)
    adv_hints = dict(hints)
    adv_hints[tier] = leaking_text
    res = validate_hint_bundle(adv_hints, student, hand, spec)
    assert res["passed"] is False, f"{name} was NOT caught!"
    assert expected_fail in res["hard_fails"], (
        f"{name}: expected {expected_fail}, got {res['hard_fails']}"
    )
