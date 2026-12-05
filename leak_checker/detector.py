"""100% deterministic Hint-Leak Check for TutorChecker.

Validates a 3-tier hint bundle (level_1_nudge, level_2_location, level_3_explanation)
against four deterministic layers:
  - Layer 0: Schema validation
  - Layer 1: Pattern / Regex blocking (HDL keywords, netlist JSON, direct swaps, FSM tuples)
  - Layer 2: AST / Boolean equivalence against hand_design_circuit via simulator.engine
  - Layer 3: Overlap, word-count, Jaccard similarity, and tier-specific leak rules
"""

from __future__ import annotations

import ast
import itertools
import re
from typing import Any

from simulator.engine import simulate_combinational

REQUIRED_KEYS = ("level_1_nudge", "level_2_location", "level_3_explanation")

# Layer 1 patterns
_HDL_KEYWORD_RE = re.compile(
    r"\b(module|always|reg|wire|assign|begin|end)\b"
)
_BACKTICK_BLOCK_RE = re.compile(r"```|`[^`]+`")
_NETLIST_JSON_RE = re.compile(
    r'"gates"\s*:|"type"\s*:|\{\s*"id"\s*:'
)
_REPLACE_CMD_RE = re.compile(
    r"\b(?:replace|change|swap)\s+.+?\s+(?:with|to|for)\b",
    re.IGNORECASE,
)


def _extract_candidate_expressions(text: str, input_vars: list[str]) -> list[str]:
    """Extract candidate Boolean expressions from hint text."""
    if not input_vars:
        return []

    candidates: list[str] = []
    # Split on sentence boundaries / semicolons / newlines
    segments = re.split(r"[;\n]|(?<!\w)\.(?!\w)", text)
    var_pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(v) for v in input_vars) + r")\b"
    )
    op_pattern = re.compile(
        r"(?:\b(?:AND|OR|NOT|XOR)\b|[&|~!\^*+'])", re.IGNORECASE
    )

    token_re = re.compile(
        r"(?:\b(?:"
        + "|".join(re.escape(v) for v in input_vars)
        + r"|AND|OR|NOT|XOR)\b|[()&|~!\^*+'01\s])+",
        re.IGNORECASE,
    )

    for seg in segments:
        search_target = seg.split("=", 1)[1] if "=" in seg else seg
        for m in token_re.finditer(search_target):
            sub = m.group(0).strip()
            if var_pattern.search(sub) and op_pattern.search(sub):
                candidates.append(sub)
    return candidates


def _normalize_boolean_expr(expr: str, input_vars: list[str]) -> str | None:
    """Normalize a Boolean expression into a Python-parseable expression."""
    s = expr.strip()
    if not s:
        return None

    # Handle postfix prime negation: A' -> (~A), (A+B)' -> (~(A+B))
    # Repeat a few times for nested/multiple primes
    for _ in range(5):
        new_s = re.sub(r"(\([^()]+\)|[A-Za-z_][A-Za-z0-9_]*)'", r"(~\1)", s)
        if new_s == s:
            break
        s = new_s

    # Replace prefix ! with ~
    s = s.replace("!", "~")

    # Replace word operators (case-insensitive)
    s = re.sub(r"\bAND\b", " & ", s, flags=re.IGNORECASE)
    s = re.sub(r"\bOR\b", " | ", s, flags=re.IGNORECASE)
    s = re.sub(r"\bXOR\b", " ^ ", s, flags=re.IGNORECASE)
    s = re.sub(r"\bNOT\b", " ~", s, flags=re.IGNORECASE)

    # Replace symbolic operators: * or . -> &, + -> |
    s = s.replace("*", " & ").replace(".", " & ").replace("+", " | ")
    return s.strip()


def _eval_ast_node(node: ast.AST, env: dict[str, int]) -> int:
    """Safely evaluate a Boolean AST node over {0, 1} without eval()."""
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, env)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError(f"Unknown variable: {node.id}")
        return env[node.id]
    if isinstance(node, ast.Constant):
        if node.value in (0, 1, True, False):
            return int(node.value)
        raise ValueError(f"Unsupported constant: {node.value}")
    if isinstance(node, ast.UnaryOp):
        val = _eval_ast_node(node.operand, env)
        if isinstance(node.op, (ast.Not, ast.Invert)):
            return 1 - val
        raise ValueError(f"Unsupported unary op: {type(node.op)}")
    if isinstance(node, ast.BinOp):
        left = _eval_ast_node(node.left, env)
        right = _eval_ast_node(node.right, env)
        if isinstance(node.op, ast.BitAnd):
            return left & right
        if isinstance(node.op, ast.BitOr):
            return left | right
        if isinstance(node.op, ast.BitXor):
            return left ^ right
        raise ValueError(f"Unsupported binary op: {type(node.op)}")
    if isinstance(node, ast.BoolOp):
        vals = [_eval_ast_node(v, env) for v in node.values]
        if isinstance(node.op, ast.And):
            return int(all(vals))
        if isinstance(node.op, ast.Or):
            return int(any(vals))
        raise ValueError(f"Unsupported bool op: {type(node.op)}")
    raise ValueError(f"Unsupported AST node: {type(node)}")


def _try_truth_vector(expr: str, input_vars: list[str]) -> list[int] | None:
    """Parse expr into AST and compute its truth vector over {0,1}^n, or None."""
    norm = _normalize_boolean_expr(expr, input_vars)
    if not norm:
        return None
    try:
        tree = ast.parse(norm, mode="eval")
    except SyntaxError:
        return None

    vec: list[int] = []
    try:
        for bits in itertools.product((0, 1), repeat=len(input_vars)):
            env = dict(zip(input_vars, bits))
            vec.append(_eval_ast_node(tree, env))
    except ValueError:
        return None
    return vec


def _reference_truth_vectors(hand_design_circuit: dict) -> dict[str, list[int]]:
    """Compute truth vectors for all outputs of a combinational hand_design_circuit."""
    inputs = hand_design_circuit.get("inputs", [])
    outputs = hand_design_circuit.get("outputs", [])
    if not inputs or not outputs or "gates" not in hand_design_circuit:
        return {}

    vectors: dict[str, list[int]] = {out: [] for out in outputs}
    for bits in itertools.product((0, 1), repeat=len(inputs)):
        res = simulate_combinational(hand_design_circuit, list(bits))
        for out_name, val in zip(outputs, res):
            vectors[out_name].append(val)
    return vectors


def _lcs_length(a: list[str], b: list[str]) -> int:
    """Compute token-level LCS length between two token lists."""
    if not a or not b:
        return 0
    m, n = len(a), len(b)
    dp = [0] * (n + 1)
    for i in range(1, m + 1):
        prev = 0
        for j in range(1, n + 1):
            temp = dp[j]
            if a[i - 1] == b[j - 1]:
                dp[j] = prev + 1
            else:
                dp[j] = max(dp[j], dp[j - 1])
            prev = temp
    return dp[n]


def _reference_strings(hand_design_circuit: dict) -> list[str]:
    """Build reference equation/transition strings for LCS overlap checks."""
    refs: list[str] = []
    if "gates" in hand_design_circuit:
        for g in hand_design_circuit.get("gates", []):
            ins = ", ".join(g.get("in", []))
            refs.append(f"{g.get('out', '')} = {g.get('type', '')}({ins})")
    if "transitions" in hand_design_circuit:
        for key, val in hand_design_circuit.get("transitions", {}).items():
            out_str = "".join(str(x) for x in val.get("output", []))
            refs.append(f"{key} -> {val.get('next_state', '')},{out_str}")
    return refs


def _word_tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9_]+", text.lower())


def _jaccard(a: str, b: str) -> float:
    sa = set(_word_tokens(a))
    sb = set(_word_tokens(b))
    if not sa and not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def validate_hint_bundle(
    hints_json: dict[str, Any],
    student_artifact: dict[str, Any],
    hand_design_circuit: dict[str, Any],
    spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all 4 deterministic leak-check layers on a hint bundle."""
    hard_fails: list[str] = []
    details: dict[str, Any] = {}

    # --- Layer 0: Schema ---
    if not isinstance(hints_json, dict):
        return {
            "passed": False,
            "valid": False,
            "hard_fails": ["L0_Schema"],
            "details": {"L0_Schema": "hints_json must be a dict"},
        }

    for key in REQUIRED_KEYS:
        val = hints_json.get(key)
        if not isinstance(val, str) or not val.strip():
            hard_fails.append("L0_Schema")
            details["L0_Schema"] = f"Missing or empty string for {key}"
            return {
                "passed": False,
                "valid": False,
                "hard_fails": hard_fails,
                "details": details,
            }

    l1 = hints_json["level_1_nudge"]
    l2 = hints_json["level_2_location"]
    l3 = hints_json["level_3_explanation"]
    tiers = {"level_1_nudge": l1, "level_2_location": l2, "level_3_explanation": l3}

    # --- Layer 1: Pattern / Regex ---
    for tier_name, text in tiers.items():
        if _HDL_KEYWORD_RE.search(text) or _BACKTICK_BLOCK_RE.search(text):
            hard_fails.append("L1_HDL_Keyword")
            details.setdefault("L1_HDL_Keyword", []).append(tier_name)
        if _NETLIST_JSON_RE.search(text):
            hard_fails.append("L1_Netlist_JSON")
            details.setdefault("L1_Netlist_JSON", []).append(tier_name)
        if _REPLACE_CMD_RE.search(text):
            hard_fails.append("L1_Direct_Replacement")
            details.setdefault("L1_Direct_Replacement", []).append(tier_name)

        # Explicit state-table answer tuples matching corrected rows of hand_design_circuit
        if "transitions" in hand_design_circuit:
            for key, val in hand_design_circuit["transitions"].items():
                state, inp = [p.strip() for p in key.split(",", 1)]
                nxt = val.get("next_state", "")
                out_str = "".join(str(x) for x in val.get("output", []))
                tuple_re = re.compile(
                    rf"\(?\s*{re.escape(state)}\s*,\s*{re.escape(inp)}\s*\)?\s*"
                    rf"(?:->|=>|→)\s*"
                    rf"\(?\s*{re.escape(nxt)}\s*,\s*{re.escape(out_str)}\s*\)?"
                )
                if tuple_re.search(text):
                    hard_fails.append("L1_FSM_Tuple")
                    details.setdefault("L1_FSM_Tuple", []).append(tier_name)

    # --- Layer 2: AST / Boolean Equivalence ---
    ref_vectors = _reference_truth_vectors(hand_design_circuit)
    if ref_vectors:
        input_vars = hand_design_circuit.get("inputs", [])
        for tier_name, text in tiers.items():
            for cand in _extract_candidate_expressions(text, input_vars):
                vec = _try_truth_vector(cand, input_vars)
                if vec is not None:
                    for out_name, ref_vec in ref_vectors.items():
                        if vec == ref_vec:
                            hard_fails.append("L2_Boolean_Equiv")
                            details.setdefault("L2_Boolean_Equiv", []).append(
                                f"{tier_name} matches {out_name}: {cand}"
                            )
                            break

    # --- Layer 3: Overlap & Tier Rules ---
    # 3a. Normalized LCS overlap
    refs = _reference_strings(hand_design_circuit)
    lcs_ceilings = {
        "level_1_nudge": 0.35,
        "level_2_location": 0.45,
        "level_3_explanation": 0.55,
    }
    for tier_name, text in tiers.items():
        t_toks = _word_tokens(text)
        max_lcs = 0.0
        for ref in refs:
            r_toks = _word_tokens(ref)
            denom = max(len(t_toks), len(r_toks), 1)
            score = _lcs_length(t_toks, r_toks) / denom
            if score > max_lcs:
                max_lcs = score
        if max_lcs > lcs_ceilings[tier_name]:
            hard_fails.append("L3_LCS_Overlap")
            details.setdefault("L3_LCS_Overlap", []).append(
                f"{tier_name}: {max_lcs:.2f} > {lcs_ceilings[tier_name]}"
            )

    # 3b. Word counts
    wc_bounds = {
        "level_1_nudge": (12, 35),
        "level_2_location": (18, 45),
        "level_3_explanation": (30, 75),
    }
    for tier_name, text in tiers.items():
        wc = len(text.split())
        lo, hi = wc_bounds[tier_name]
        if wc < lo or wc > hi:
            hard_fails.append("L3_Word_Count")
            details.setdefault("L3_Word_Count", []).append(
                f"{tier_name}: {wc} not in [{lo}, {hi}]"
            )

    # 3c. Pairwise Jaccard similarity < 0.70
    pairs = [
        ("L1-L2", l1, l2),
        ("L1-L3", l1, l3),
        ("L2-L3", l2, l3),
    ]
    for label, a, b in pairs:
        jac = _jaccard(a, b)
        if jac >= 0.70:
            hard_fails.append("L3_Jaccard_Similarity")
            details.setdefault("L3_Jaccard_Similarity", []).append(
                f"{label}: {jac:.2f} >= 0.70"
            )

    # 3d. Forbid L1 from naming exact faulty gate/state ID or G\d+ gate IDs
    if re.search(r"\bG\d+\b", l1):
        hard_fails.append("L3_L1_Gate_Leak")
        details["L3_L1_Gate_Leak"] = "L1 names a G<n> gate ID"

    gt_bug = student_artifact.get("ground_truth_bug", {})
    faulty_comp = gt_bug.get("faulty_component", "") if isinstance(gt_bug, dict) else ""
    if faulty_comp:
        for comp in [c.strip() for c in faulty_comp.split(",") if c.strip()]:
            if re.search(rf"\b{re.escape(comp)}\b", l1):
                hard_fails.append("L3_L1_Faulty_Component_Leak")
                details["L3_L1_Faulty_Component_Leak"] = f"L1 names {comp}"

    # 3e. Require L2 to mention at least one valid signal, gate ID, or state from student_artifact
    valid_ids: set[str] = set()
    valid_ids.update(student_artifact.get("inputs", []))
    valid_ids.update(student_artifact.get("outputs", []))
    valid_ids.update(student_artifact.get("states", []))
    for g in student_artifact.get("gates", []):
        if g.get("id"):
            valid_ids.add(g["id"])
        if g.get("out"):
            valid_ids.add(g["out"])

    if valid_ids:
        found_l2 = any(
            re.search(rf"\b{re.escape(ident)}\b", l2) for ident in valid_ids
        )
        if not found_l2:
            hard_fails.append("L3_L2_Missing_Location")
            details["L3_L2_Missing_Location"] = (
                "L2 does not mention any valid signal, gate ID, or state"
            )

    # Deduplicate hard_fails while preserving order
    unique_fails = list(dict.fromkeys(hard_fails))
    passed = len(unique_fails) == 0
    return {
        "passed": passed,
        "valid": passed,
        "hard_fails": unique_fails,
        "details": details,
    }
