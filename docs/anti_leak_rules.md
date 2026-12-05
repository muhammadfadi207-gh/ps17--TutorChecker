# TutorChecker Anti-Leak Rules & Deterministic Guardrails

TutorChecker enforces a **100% deterministic, zero-AI Hint-Leak Check** implemented in [`leak_checker/detector.py`](../leak_checker/detector.py) (`validate_hint_bundle`). Every LLM-generated hint bundle must pass all four layers before any hint is shown to a student.

---

## 1. Zero-HDL Constraint

No Verilog, SystemVerilog, or VHDL is used anywhere in TutorChecker—neither in the simulator/circuit bank nor in student-facing hints. All circuits are represented as **Python gate-level netlists** (combinational) and **state transition tables** (sequential).

To prevent an LLM from bypassing netlist-level pedagogy by emitting HDL code, Layer 1 blocks all HDL syntax and code blocks.

---

## 2. Hint Bundle Schema (`L0_Schema`)

Every hint bundle must be a JSON object containing three non-empty string fields:

| Field | Pedagogical Role |
| --- | --- |
| `level_1_nudge` | High-level conceptual nudge pointing toward the failing behavior without naming gates or fixes. |
| `level_2_location` | Localized clue directing attention to a valid signal, gate ID, or state in the student's circuit. |
| `level_3_explanation` | Detailed conceptual explanation of the underlying digital-logic misconception without giving the answer. |

Missing keys, non-string values, or whitespace-only strings trigger `L0_Schema` immediately.

---

## 3. Four-Layer Validation Specification

### Layer 0 — Schema Validation
- Verifies `hints_json` is a `dict` and all three required keys (`level_1_nudge`, `level_2_location`, `level_3_explanation`) are non-empty strings (`L0_Schema`).

### Layer 1 — Pattern & Regex Blocking
Applied independently to all three hint tiers:
- **`L1_HDL_Keyword`**: Blocks Verilog/VHDL keywords matching `\b(module|always|reg|wire|assign|begin|end)\b` and any Markdown backtick code spans/fences (`` ``` `` or `` `...` ``).
- **`L1_Netlist_JSON`**: Blocks raw netlist JSON fragments matching `"gates"\s*:`, `"type"\s*:`, or `\{\s*"id"\s*:`.
- **`L1_Direct_Replacement`**: Blocks imperative fix instructions matching `\b(?:replace|change|swap)\s+.+?\s+(?:with|to|for)\b` (case-insensitive).
- **`L1_FSM_Tuple`**: For sequential circuits with `transitions` in `hand_design_circuit`, blocks explicit state-table answer tuples `(state, input) -> (next_state, output)` (supporting `->`, `=>`, or `→`) that match corrected rows of the reference design.

### Layer 2 — AST & Boolean Equivalence Check
Applied to combinational circuits when `hand_design_circuit` defines `inputs`, `outputs`, and `gates`:
- **`L2_Boolean_Equiv`**: Extracts candidate Boolean expressions mentioning input variables and logic operators (`AND`, `OR`, `NOT`, `XOR`, `&`, `|`, `~`, `!`, `^`, `*`, `+`, `'`).
- Normalizes postfix primes (`A'`), `!`, word operators, and symbolic operators (`*`/`.` $\to$ `&`, `+` $\to$ `|`), then parses safely using Python's `ast.parse(..., mode="eval")` (without `eval()`).
- Evaluates the parsed AST over all $2^n$ input combinations and compares the resulting truth vector against `simulate_combinational(hand_design_circuit, ...)` for every output. Any exact truth-vector match fails with `L2_Boolean_Equiv`.

### Layer 3 — Overlap, Word-Count, Similarity & Tier Rules
- **`L3_LCS_Overlap`**: Computes normalized token-level Longest Common Subsequence (`LCS / max(len(tier_tokens), len(ref_tokens), 1)`) against reference gate equations (`out = TYPE(in1, in2)`) and FSM transition strings. Ceilings:
  - `level_1_nudge`: $\le 0.35$
  - `level_2_location`: $\le 0.45$
  - `level_3_explanation`: $\le 0.55$
- **`L3_Word_Count`**: Enforces strict whitespace-delimited word-count bounds per tier:
  - `level_1_nudge`: **12–35 words**
  - `level_2_location`: **18–45 words**
  - `level_3_explanation`: **30–75 words**
- **`L3_Jaccard_Similarity`**: Pairwise word-token Jaccard similarity across `(L1-L2)`, `(L1-L3)`, and `(L2-L3)` must be strictly **$< 0.70$** so tiers do not paraphrase one another.
- **`L3_L1_Gate_Leak` & `L3_L1_Faulty_Component_Leak`**: `level_1_nudge` must **not** name any `G<n>` gate identifier (`\bG\d+\b`) or any component listed in `student_artifact["ground_truth_bug"]["faulty_component"]`.
- **`L3_L2_Missing_Location`**: `level_2_location` **must** reference at least one valid identifier (`inputs`, `outputs`, `states`, gate `id`, or gate `out`) from `student_artifact`.

---

## 4. Repair Loop & Safe Fallback

If `validate_hint_bundle` reports any violation, [`agent/orchestrator.py`](../agent/orchestrator.py) feeds the exact violation codes back to the LLM in a structured repair prompt for up to `MAX_REPAIRS = 3` attempts. If all 3 repair attempts fail, TutorChecker suppresses LLM output and returns `FALLBACK_AFTER_3_REPAIRS`, presenting only the deterministically verified minimal failing case.
