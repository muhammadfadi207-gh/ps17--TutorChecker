"""Simulation engine for combinational netlists and sequential FSMs."""

from simulator.validator import validate_circuit


def _eval_gate(gate_type: str, inputs: list[int]) -> int:
    if gate_type == "NOT":
        return 1 - inputs[0]
    if gate_type == "BUF":
        return inputs[0]
    if gate_type == "AND":
        return int(all(inputs))
    if gate_type == "OR":
        return int(any(inputs))
    if gate_type == "NAND":
        return 1 - int(all(inputs))
    if gate_type == "NOR":
        return 1 - int(any(inputs))
    if gate_type == "XOR":
        res = 0
        for v in inputs:
            res ^= v
        return res
    if gate_type == "XNOR":
        res = 0
        for v in inputs:
            res ^= v
        return 1 - res
    raise ValueError(f"Unsupported gate type: {gate_type}")


def simulate_combinational(circuit_dict: dict, input_vec: list[int]) -> list[int]:
    """Evaluate a combinational circuit in topological order for a given input vector."""
    is_valid, errors, topo_order = validate_circuit(circuit_dict)
    if not is_valid:
        raise ValueError(f"Invalid circuit: {'; '.join(errors)}")

    primary_inputs = circuit_dict.get("inputs", [])
    if len(input_vec) != len(primary_inputs):
        raise ValueError(
            f"Expected {len(primary_inputs)} inputs ({primary_inputs}), got {len(input_vec)}."
        )

    nets: dict[str, int] = {"0": 0, "1": 1}
    for name, val in zip(primary_inputs, input_vec):
        nets[name] = int(val)

    for gate in topo_order:
        in_vals = [nets[net_name] for net_name in gate.get("in", [])]
        nets[gate["out"]] = _eval_gate(gate["type"], in_vals)

    return [nets[out_name] for out_name in circuit_dict.get("outputs", [])]


def simulate_sequential(
    circuit_dict: dict,
    input_seq: list[int] | list[list[int]],
    start_state: str | None = None,
) -> tuple[list[list[int]], list[str]]:
    """Step an FSM clock-by-clock from start_state (default reset_state).

    Returns (outputs_per_cycle, visited_states_after_each_cycle).
    """
    is_valid, errors, _ = validate_circuit(circuit_dict)
    if not is_valid:
        raise ValueError(f"Invalid FSM: {'; '.join(errors)}")

    current_state = start_state if start_state is not None else circuit_dict["reset_state"]
    transitions = circuit_dict["transitions"]

    outputs_per_cycle: list[list[int]] = []
    visited_states: list[str] = []

    for inp in input_seq:
        if isinstance(inp, (list, tuple)):
            inp_str = "".join(str(int(b)) for b in inp)
        else:
            inp_str = str(int(inp))

        key = f"{current_state},{inp_str}"
        if key not in transitions:
            raise ValueError(f"Missing transition for '{key}'.")

        trans = transitions[key]
        next_state = trans["next_state"]
        out_vec = list(trans["output"])

        outputs_per_cycle.append(out_vec)
        visited_states.append(next_state)
        current_state = next_state

    return outputs_per_cycle, visited_states
