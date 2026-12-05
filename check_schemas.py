import json
import os
import re
import sys
from pathlib import Path

try:
    import jsonschema
    HAS_JSONSCHEMA = True
except ImportError:
    HAS_JSONSCHEMA = False

ROOT = Path(__file__).resolve().parent
BANK = ROOT / "circuit_bank"

HDL_KEYWORDS = [
    "module", "endmodule", "always", "posedge", "negedge",
    "wire", "reg", "assign", "entity", "architecture",
    "std_logic", "verilog", "vhdl"
]

HINT_BOUNDS = {
    "level_1_nudge": (15, 30),
    "level_2_location": (20, 40),
    "level_3_explanation": (35, 65),
}


def check_no_hdl(text: str, rel_path: str) -> list[str]:
    errors = []
    lower = text.lower()
    for kw in HDL_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            errors.append(f"{rel_path}: forbidden HDL keyword '{kw}' found")
    return errors


def validate_against_schema(data: dict, schema: dict, rel_path: str) -> list[str]:
    errors = []
    if HAS_JSONSCHEMA:
        try:
            jsonschema.validate(instance=data, schema=schema)
        except jsonschema.ValidationError as e:
            errors.append(f"{rel_path}: schema validation error: {e.message}")
    else:
        for req in schema.get("required", []):
            if req not in data:
                errors.append(f"{rel_path}: missing required key '{req}'")
    return errors


def main() -> int:
    comb_schema = json.loads((BANK / "SCHEMA_COMBINATIONAL.json").read_text(encoding="utf-8"))
    seq_schema = json.loads((BANK / "SCHEMA_SEQUENTIAL.json").read_text(encoding="utf-8"))

    folders = ["specs", "hand_designs", "faulty_circuits", "instructor_hints"]
    exercises = [f"C{i:02d}" for i in range(1, 11)]

    total_files = 0
    errors: list[str] = []

    for folder in folders:
        for ex in exercises:
            path = BANK / folder / f"{ex}.json"
            rel_path = f"circuit_bank/{folder}/{ex}.json"
            if not path.exists():
                errors.append(f"{rel_path}: file missing")
                continue

            total_files += 1
            raw = path.read_text(encoding="utf-8")
            errors.extend(check_no_hdl(raw, rel_path))

            try:
                data = json.loads(raw)
            except json.JSONDecodeError as e:
                errors.append(f"{rel_path}: invalid JSON: {e}")
                continue

            if data.get("exercise_id") != ex:
                errors.append(f"{rel_path}: exercise_id '{data.get('exercise_id')}' != '{ex}'")

            is_seq = ex in {"C08", "C09", "C10"}

            if folder in {"hand_designs", "faulty_circuits"}:
                schema = seq_schema if is_seq else comb_schema
                errors.extend(validate_against_schema(data, schema, rel_path))

                if folder == "faulty_circuits":
                    gtb = data.get("ground_truth_bug")
                    if not isinstance(gtb, dict):
                        errors.append(f"{rel_path}: missing ground_truth_bug object")
                    else:
                        for k in ("kc_tag", "faulty_component", "label"):
                            if not gtb.get(k):
                                errors.append(f"{rel_path}: ground_truth_bug.{k} missing or empty")

            elif folder == "instructor_hints":
                for key, (lo, hi) in HINT_BOUNDS.items():
                    val = data.get(key, "")
                    if not isinstance(val, str) or not val.strip():
                        errors.append(f"{rel_path}: missing or empty '{key}'")
                        continue
                    wc = len(val.split())
                    if not (lo <= wc <= hi):
                        errors.append(f"{rel_path}: {key} word count {wc} not in [{lo}, {hi}]")

    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        print(f"FAILED ({len(errors)} errors across {total_files} files)")
        return 1

    if total_files != 40:
        print(f"ERROR: expected 40 files, found {total_files}")
        return 1

    print("ALL 40 FILES PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
