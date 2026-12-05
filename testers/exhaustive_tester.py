

from itertools import product
from typing import Callable

from simulator.cost_counter import compute_cost
from simulator.engine import simulate_combinational, simulate_sequential
from simulator.validator import validate_circuit


def _first_mismatch_index(expected: list[list[int]], actual: list[list[int]]) -> int | None:
    """Return 0-based cycle index where two output sequences first differ."""
    limit = min(len(expected), len(actual))
    for idx in range(limit):
        if expected[idx] != actual[idx]:
            return idx
    if len(expected) != len(actual):
        return limit
    return None


def check_comb(circuit: dict, ref_fn: Callable[[list[int]], list[int]]) -> dict:
    
    inputs = circuit["inputs"]
    total_tests = 1 << len(inputs)
    failures: list[dict] = []

    for bits in product([0, 1], repeat=len(inputs)):
        vec = list(bits)
        actual = simulate_combinational(circuit, vec)
        expected = ref_fn(vec)
        if actual != expected:
            failures.append({
                "input": vec,
                "expected": expected,
                "actual": actual,
            })

    return {
        "total_tests": total_tests,
        "failing_count": len(failures),
        "failing_pct": round((len(failures) / total_tests) * 100.0, 2) if total_tests else 0.0,
        "sample_failures": failures[:4],  # Cap sample list to keep LLM prompts compact
    }


def check_fsm(circuit: dict, ref_fn: Callable[[list[int]], list[list[int]]]) -> dict:
    """
    Enumerate input sequences shortest-first for lengths 1..8 (256 length-8 sequences).
    Because shorter sequences run first, the first failure found is a shortest counterexample.
    """
    reset_state = circuit.get("reset_state")
    shortest_fail: dict | None = None
    fail_len8_count = 0

    for length in range(1, 9):
        for bits in product([0, 1], repeat=length):
            seq = list(bits)
            actual_out, visited_states = simulate_sequential(circuit, seq, start_state=reset_state)
            expected_out = ref_fn(seq)
            if actual_out != expected_out:
                if shortest_fail is None:
                    shortest_fail = {
                        "sequence": seq,
                        "sequence_str": "".join(str(b) for b in seq),
                        "length": length,
                        "expected_output": expected_out,
                        "actual_output": actual_out,
                        "visited_states": visited_states,
                        "first_diff_cycle": _first_mismatch_index(expected_out, actual_out),
                    }
                if length == 8:
                    fail_len8_count += 1

    total_len8 = 256
    return {
        "total_len8_tests": total_len8,
        "failing_len8_count": fail_len8_count,
        "failing_len8_pct": round((fail_len8_count / total_len8) * 100.0, 2),
        "shortest_failure": shortest_fail,
    }


def check_unused_state_recovery(circuit: dict, valid_states: set[str]) -> list[str]:
    """
    For counters with unused states, start in each unused state and clock 8 cycles with input=1.
    Any state that fails to return to `valid_states` is reported as a lock-up state.
    """
    all_states = circuit.get("states", [])
    unused_states = [s for s in all_states if s not in valid_states]
    lockup_states: list[str] = []

    for state in unused_states:
        _, visited = simulate_sequential(circuit, [1] * 8, start_state=state)
        recovered = any(st in valid_states for st in visited)
        if not recovered:
            lockup_states.append(state)

    return lockup_states


def run_exhaustive_test(circuit: dict, ref_fn: Callable, spec: dict | None = None) -> dict:
    """Validate circuit structure, run exhaustive tests, and return a compact report/digest."""
    spec = spec or {}
    is_valid, errors, _ = validate_circuit(circuit)
    cost = compute_cost(circuit)

    if not is_valid:
        return {
            "status": "STRUCTURAL_ERROR",
            "errors": errors,
            "cost": cost,
        }

    block_type = circuit.get("block_type") or spec.get("block_type")

    if block_type == "FSM":
        fsm_res = check_fsm(circuit, ref_fn)
        is_counter = bool(spec.get("is_counter", False) or circuit.get("exercise_id") == "C09")
        valid_states = set(spec.get("valid_states", ["S0", "S1", "S2", "S3", "S4", "S5"]))
        lockups = check_unused_state_recovery(circuit, valid_states) if is_counter else []

        passed = fsm_res["shortest_failure"] is None and len(lockups) == 0
        return {
            "status": "PASS" if passed else "FAIL",
            "cost": cost,
            "digest": {
                "mode": "FSM_BFS_LEN8",
                "total_tests": fsm_res["total_len8_tests"],
                "failing_count": fsm_res["failing_len8_count"],
                "failing_pct": fsm_res["failing_len8_pct"],
                "shortest_failure": fsm_res["shortest_failure"],
                "lockup_states": lockups,
            },
        }

    comb_res = check_comb(circuit, ref_fn)
    passed = comb_res["failing_count"] == 0
    return {
        "status": "PASS" if passed else "FAIL",
        "cost": cost,
        "digest": {
            "mode": "COMBINATIONAL_EXHAUSTIVE",
            "total_tests": comb_res["total_tests"],
            "failing_count": comb_res["failing_count"],
            "failing_pct": comb_res["failing_pct"],
            "sample_failures": comb_res["sample_failures"],
        },
    }