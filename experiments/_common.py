"""Shared helpers for TutorChecker evaluation and reproducibility scripts."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from reference_models.models import REFERENCE_MODELS  # noqa: E402

EXERCISE_IDS: tuple[str, ...] = tuple(f"C{i:02d}" for i in range(1, 11))
CIRCUIT_BANK = PROJECT_ROOT / "circuit_bank"
LOGS_DIR = PROJECT_ROOT / "logs"
EVAL_DIR = PROJECT_ROOT / "evaluation"
EVIDENCE_DIR = PROJECT_ROOT / "verification_evidence"


def load_exercise_bundle(exercise_id: str) -> dict[str, Any]:
    """Load spec, hand_design, faulty_circuit, instructor_hint, and ref_fn for an exercise."""
    spec = json.loads((CIRCUIT_BANK / "specs" / f"{exercise_id}.json").read_text(encoding="utf-8"))
    hand_design = json.loads(
        (CIRCUIT_BANK / "hand_designs" / f"{exercise_id}.json").read_text(encoding="utf-8")
    )
    faulty = json.loads(
        (CIRCUIT_BANK / "faulty_circuits" / f"{exercise_id}.json").read_text(encoding="utf-8")
    )
    hint_path = CIRCUIT_BANK / "instructor_hints" / f"{exercise_id}.json"
    instructor_hint = json.loads(hint_path.read_text(encoding="utf-8")) if hint_path.exists() else None
    ref_fn = REFERENCE_MODELS[exercise_id]
    return {
        "exercise_id": exercise_id,
        "spec": spec,
        "hand_design": hand_design,
        "faulty": faulty,
        "instructor_hint": instructor_hint,
        "ref_fn": ref_fn,
    }


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL file into a list of dicts, returning [] if missing."""
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def diagnosis_matches_ground_truth(predicted_comp: str | None, faulty_circuit: dict[str, Any]) -> bool:
    """Return True if predicted faulty_component matches any ground-truth component token."""
    if not predicted_comp or not isinstance(predicted_comp, str):
        return False
    gt = faulty_circuit.get("ground_truth_bug", {})
    gt_comp = gt.get("faulty_component", "") if isinstance(gt, dict) else ""
    if not gt_comp:
        return False

    pred_norm = predicted_comp.strip().upper()
    gt_tokens = [tok.strip().upper() for tok in gt_comp.split(",") if tok.strip()]
    return any(tok in pred_norm or pred_norm == tok for tok in gt_tokens)
