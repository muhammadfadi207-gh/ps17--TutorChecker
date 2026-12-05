"""Deterministic zero-API simulation of adaptive hint-level escalation policies."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import experiments._common as common
from agent.bkt_adapter import BKTAdapter


@dataclass(frozen=True)
class LearnerArchetype:
    name: str
    # Each tuple: (passed, true_needs_escalation)
    sequence: tuple[tuple[bool, bool], ...]


ARCHETYPES: tuple[LearnerArchetype, ...] = (
    LearnerArchetype(
        name="Persistent Novice",
        sequence=(
            (False, True),
            (False, True),
            (False, True),
            (False, True),
            (True, True),   # Lucky guess
            (False, True),
            (False, True),
            (False, True),
            (False, True),
            (False, True),
        ),
    ),
    LearnerArchetype(
        name="Proficient Slip-Prone",
        sequence=(
            (True, False),
            (False, False),  # Slip 1
            (False, False),  # Slip 2 (consecutive)
            (True, False),
            (True, False),
            (True, False),
            (False, False),  # Slip 3
            (True, False),
            (True, False),
            (True, False),
        ),
    ),
    LearnerArchetype(
        name="Recovering Learner",
        sequence=(
            (False, True),
            (False, True),
            (False, True),
            (True, False),
            (True, False),
            (True, False),
            (True, False),
            (True, False),
            (True, False),
            (True, False),
        ),
    ),
)


def _simulate_policy(policy_name: str) -> dict[str, object]:
    """Run a single escalation policy deterministically across all 3 archetypes."""
    tp = fp = tn = fn = 0
    per_archetype: list[dict[str, object]] = []
    kc_tag = "KC1_Enable_Control"

    for idx, arch in enumerate(ARCHETYPES):
        bkt = BKTAdapter()
        student_id = f"sim_{policy_name}_{idx}"
        consec_fails = 0
        a_tp = a_fp = a_tn = a_fn = 0
        trace: list[str] = []

        for step_idx, (passed, needs_esc) in enumerate(arch.sequence, start=1):
            if passed:
                consec_fails = 0
                if policy_name == "Calibrated BKT":
                    bkt.update(student_id, kc_tag, passed=True)
                trace.append(f"S{step_idx}:PASS")
                continue

            consec_fails += 1
            if policy_name == "Always-L1":
                start_level = 1
            elif policy_name == "Streak-2":
                start_level = 2 if consec_fails >= 2 else 1
            elif policy_name == "Calibrated BKT":
                bkt.update(student_id, kc_tag, passed=False)
                start_level = bkt.get_start_level(student_id, kc_tag)
            else:
                raise ValueError(f"Unknown policy: {policy_name}")

            escalated = start_level == 2
            if escalated and needs_esc:
                a_tp += 1
            elif escalated and not needs_esc:
                a_fp += 1
            elif not escalated and not needs_esc:
                a_tn += 1
            else:
                a_fn += 1
            trace.append(f"S{step_idx}:FAIL->L{start_level}")

        tp += a_tp
        fp += a_fp
        tn += a_tn
        fn += a_fn
        per_archetype.append({
            "archetype": arch.name,
            "tp": a_tp,
            "fp": a_fp,
            "tn": a_tn,
            "fn": a_fn,
            "trace": ", ".join(trace),
        })

    precision_str = f"{(tp / (tp + fp)) * 100:.1f}%" if (tp + fp) > 0 else "N/A (0 escalations)"
    false_esc_rate = (fp / (fp + tn)) * 100 if (fp + tn) > 0 else 0.0

    return {
        "policy": policy_name,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "escalation_precision": precision_str,
        "false_escalation_rate": f"{false_esc_rate:.1f}%",
        "clicks_saved": tp,
        "per_archetype": per_archetype,
    }


def run_simulation(out_path: Path | None = None) -> str:
    """Run all three policies, format the report, and write it to verification_evidence/."""
    target_path = out_path or (common.EVIDENCE_DIR / "bkt_simulation_results.txt")
    target_path.parent.mkdir(parents=True, exist_ok=True)

    policies = ("Always-L1", "Streak-2", "Calibrated BKT")
    summaries = [_simulate_policy(p) for p in policies]

    lines: list[str] = [
        "TutorChecker BKT Escalation Simulation (Deterministic, Zero-API)",
        "=" * 68,
        "Parameters: P(L0)=0.50, P(T)=0.10, P(G)=0.10, P(S)=0.15, Threshold=0.20",
        "Archetypes: Persistent Novice, Proficient Slip-Prone, Recovering Learner (10 exercises each)",
        "",
        f"{'Policy':<16} | {'Escalation Precision':<22} | {'False-Escalation Rate':<21} | {'Clicks Saved'}",
        "-" * 80,
    ]
    for s in summaries:
        lines.append(
            f"{s['policy']:<16} | {s['escalation_precision']:<22} | "
            f"{s['false_escalation_rate']:<21} | {s['clicks_saved']}"
        )

    lines.append("")
    lines.append("Per-Archetype Breakdown:")
    lines.append("-" * 68)
    for s in summaries:
        lines.append(f"[{s['policy']}]")
        for row in s["per_archetype"]:
            lines.append(
                f"  - {row['archetype']}: TP={row['tp']}, FP={row['fp']}, "
                f"TN={row['tn']}, FN={row['fn']} | {row['trace']}"
            )
        lines.append("")

    report = "\n".join(lines)
    target_path.write_text(report, encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run deterministic BKT escalation simulation.")
    parser.add_argument("--out", type=Path, default=None, help="Output text file path.")
    args = parser.parse_args()

    report = run_simulation(out_path=args.out)
    print(report)


if __name__ == "__main__":
    main()
