"""Circuit validator for combinational gate netlists and sequential FSM state tables."""

from collections import deque
from itertools import product

LEGAL_GATES = {"NOT", "BUF", "AND", "OR", "NAND", "NOR", "XOR", "XNOR"}
CONSTANTS = {"0", "1"}


def _validate_fsm(circuit_dict: dict) -> tuple[bool, list[str], list[dict]]:
    errors: list[str] = []
    states = circuit_dict.get("states", [])
    state_set = set(states)
    reset_state = circuit_dict.get("reset_state")
    inputs = circuit_dict.get("inputs", [])
    transitions = circuit_dict.get("transitions", {})

    if not states:
        errors.append("FSM must define a non-empty 'states' list.")
    if reset_state not in state_set:
        errors.append(f"reset_state '{reset_state}' is not in states {states}.")

    num_inputs = len(inputs)
    expected_input_combos = ["".join(str(b) for b in bits) for bits in product((0, 1), repeat=num_inputs)]

    for state in states:
        for combo in expected_input_combos:
            key = f"{state},{combo}"
            if key not in transitions:
                errors.append(f"Missing transition for '{key}'.")
            else:
                next_state = transitions[key].get("next_state")
                if next_state not in state_set:
                    errors.append(
                        f"Transition '{key}' has next_state '{next_state}' not in states."
                    )

    return (len(errors) == 0, errors, [])


def _validate_combinational(circuit_dict: dict) -> tuple[bool, list[str], list[dict]]:
    errors: list[str] = []
    primary_inputs = set(circuit_dict.get("inputs", []))
    gates = circuit_dict.get("gates", [])

    # Check legal gates and multi-driven nets
    driver_map: dict[str, dict] = {}
    for gate in gates:
        gate_id = gate.get("id", "<unknown>")
        gate_type = gate.get("type")
        out_net = gate.get("out")

        if gate_type not in LEGAL_GATES:
            errors.append(f"Gate '{gate_id}' has illegal type '{gate_type}'.")

        if not out_net:
            errors.append(f"Gate '{gate_id}' is missing an 'out' net.")
            continue

        if out_net in primary_inputs or out_net in CONSTANTS:
            errors.append(f"Gate '{gate_id}' drives primary input or constant net '{out_net}'.")
        elif out_net in driver_map:
            errors.append(
                f"Multi-driven net '{out_net}' (driven by '{driver_map[out_net].get('id')}' and '{gate_id}')."
            )
        else:
            driver_map[out_net] = gate

    # Check floating nets (every gate input must be a primary input, constant, or gate output)
    valid_sources = primary_inputs | CONSTANTS | set(driver_map.keys())
    for gate in gates:
        gate_id = gate.get("id", "<unknown>")
        for in_net in gate.get("in", []):
            if in_net not in valid_sources:
                errors.append(f"Floating net '{in_net}' at input of gate '{gate_id}'.")

    if errors:
        return (False, errors, [])

    # Kahn's topological sort
    in_degree: dict[str, int] = {gate["out"]: 0 for gate in gates}
    dependents: dict[str, list[str]] = {gate["out"]: [] for gate in gates}

    for gate in gates:
        out_net = gate["out"]
        seen_deps: set[str] = set()
        for in_net in gate.get("in", []):
            if in_net in driver_map and in_net not in seen_deps:
                seen_deps.add(in_net)
                in_degree[out_net] += 1
                dependents[in_net].append(out_net)

    queue: deque[str] = deque(net for net, deg in in_degree.items() if deg == 0)
    topo_order: list[dict] = []

    while queue:
        net = queue.popleft()
        topo_order.append(driver_map[net])
        for dep_net in dependents[net]:
            in_degree[dep_net] -= 1
            if in_degree[dep_net] == 0:
                queue.append(dep_net)

    if len(topo_order) != len(gates):
        errors.append("Combinational loop detected: netlist is not a DAG.")
        return (False, errors, [])

    return (True, [], topo_order)


def validate_circuit(circuit_dict: dict) -> tuple[bool, list[str], list[dict]]:
    """Validate a combinational netlist or sequential FSM state table.

    Returns (is_valid, errors, topo_order).
    """
    if circuit_dict.get("block_type") == "FSM" or "states" in circuit_dict:
        return _validate_fsm(circuit_dict)
    return _validate_combinational(circuit_dict)
