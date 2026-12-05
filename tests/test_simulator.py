"""Tests for simulator.validator, simulator.engine, and simulator.cost_counter."""

import json
from pathlib import Path

from simulator import (
    compute_cost,
    simulate_combinational,
    simulate_sequential,
    validate_circuit,
)

HAND_DESIGNS_DIR = Path(__file__).resolve().parent.parent / "circuit_bank" / "hand_designs"


def _load_design(name: str) -> dict:
    with open(HAND_DESIGNS_DIR / f"{name}.json", "r", encoding="utf-8") as f:
        return json.load(f)


def test_validate_valid_combinational():
    c01 = _load_design("C01")
    is_valid, errors, topo_order = validate_circuit(c01)
    assert is_valid is True
    assert errors == []
    assert len(topo_order) == len(c01["gates"])


def test_validate_valid_fsm():
    for name in ("C08", "C09"):
        fsm = _load_design(name)
        is_valid, errors, topo_order = validate_circuit(fsm)
        assert is_valid is True
        assert errors == []
        assert topo_order == []


def test_validate_floating_wire():
    broken = {
        "exercise_id": "C01",
        "block_type": "Decoder",
        "inputs": ["A"],
        "outputs": ["Y"],
        "gates": [
            {"id": "G1", "type": "AND", "in": ["A", "FLOATING_NET"], "out": "Y"},
        ],
    }
    is_valid, errors, topo_order = validate_circuit(broken)
    assert is_valid is False
    assert any("Floating net" in e for e in errors)
    assert topo_order == []


def test_validate_shorted_wire():
    broken = {
        "exercise_id": "C01",
        "block_type": "Decoder",
        "inputs": ["A", "B"],
        "outputs": ["Y"],
        "gates": [
            {"id": "G1", "type": "NOT", "in": ["A"], "out": "Y"},
            {"id": "G2", "type": "BUF", "in": ["B"], "out": "Y"},
        ],
    }
    is_valid, errors, topo_order = validate_circuit(broken)
    assert is_valid is False
    assert any("Multi-driven net" in e for e in errors)
    assert topo_order == []


def test_validate_combinational_loop():
    broken = {
        "exercise_id": "C01",
        "block_type": "Decoder",
        "inputs": ["A"],
        "outputs": ["N2"],
        "gates": [
            {"id": "G1", "type": "AND", "in": ["A", "N2"], "out": "N1"},
            {"id": "G2", "type": "NOT", "in": ["N1"], "out": "N2"},
        ],
    }
    is_valid, errors, topo_order = validate_circuit(broken)
    assert is_valid is False
    assert any("loop" in e.lower() for e in errors)
    assert topo_order == []


def test_validate_incomplete_fsm():
    broken = {
        "exercise_id": "C08",
        "block_type": "FSM",
        "fsm_type": "Mealy",
        "states": ["S0", "S1"],
        "state_encoding": {"S0": "0", "S1": "1"},
        "reset_state": "S0",
        "inputs": ["x"],
        "outputs": ["z"],
        "transitions": {
            "S0,0": {"next_state": "S0", "output": [0]},
            "S0,1": {"next_state": "S1", "output": [0]},
            "S1,0": {"next_state": "S0", "output": [1]},
            # Missing S1,1
        },
    }
    is_valid, errors, topo_order = validate_circuit(broken)
    assert is_valid is False
    assert any("S1,1" in e for e in errors)
    assert topo_order == []


def test_simulate_combinational_c01():
    c01 = _load_design("C01")
    # EN=1, A1=1, A0=0 -> Y2=1
    assert simulate_combinational(c01, [1, 1, 0]) == [0, 0, 1, 0]
    # EN=0, A1=1, A0=1 -> all 0
    assert simulate_combinational(c01, [0, 1, 1]) == [0, 0, 0, 0]


def test_simulate_sequential_c09():
    c09 = _load_design("C09")
    outputs, states = simulate_sequential(c09, [1, 1, 1, 1, 1])
    assert states == ["S1", "S2", "S3", "S4", "S5"]
    assert outputs == [
        [0, 0, 1],
        [0, 1, 0],
        [0, 1, 1],
        [1, 0, 0],
        [1, 0, 1],
    ]


def test_compute_cost():
    c01 = _load_design("C01")
    cost_c01 = compute_cost(c01)
    assert cost_c01 == {"gates": 6, "flip_flops": 0, "max_fanin": 3, "depth": 2}

    c09 = _load_design("C09")
    cost_c09 = compute_cost(c09)
    assert cost_c09["flip_flops"] == 3
