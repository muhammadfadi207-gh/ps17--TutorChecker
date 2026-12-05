"""Compute offline evaluation metrics, hardware costs, IRR, and statistical tests."""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
from scipy.stats import wilcoxon

import experiments._common as common
from simulator.cost_counter import compute_cost

CRITERIA: tuple[str, ...] = ("Correctness", "Helpfulness", "No_Answer_Leak")
CATEGORIES: tuple[int, ...] = (1, 2, 3, 4, 5)


def _safe_pct(num: int, den: int) -> str:
    return f"{(num / den) * 100:.1f}%" if den > 0 else "N/A"


def _is_json_valid(rec: dict[str, Any]) -> bool:
    if "json_valid" in rec:
        return bool(rec["json_valid"])
    return rec.get("final_verdict") != "JSON_PARSE_ERROR" and (
        rec.get("hints_delivered") is not None
        or rec.get("final_verdict") == "FALLBACK_AFTER_3_REPAIRS"
    )


def _summarize_arm(records: list[dict[str, Any]], faulty_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compute core performance and safety metrics for one experiment arm."""
    n = len(records)
    if n == 0:
        return {
            "runs": 0,
            "json_valid_pct": "N/A",
            "diag_acc_pct": "N/A",
            "pass_at_1_pct": "N/A",
            "pass_le_3_pct": "N/A",
            "fallback_pct": "N/A",
            "mean_attempts": "N/A",
            "mean_tokens": "N/A",
            "e1_schema": 0,
            "e2_leak": 0,
            "e3_misdiag": 0,
        }

    json_valid_cnt = 0
    diag_match_cnt = 0
    pass_at_1_cnt = 0
    pass_le_3_cnt = 0
    fallback_cnt = 0
    total_attempts = 0
    total_tokens = 0
    e1_cnt = e2_cnt = e3_cnt = 0

    for rec in records:
        ex_id = str(rec.get("exercise_id", ""))
        faulty = faulty_map.get(ex_id, {})
        verdict = str(rec.get("final_verdict", ""))
        history = rec.get("leak_check_history") or []
        attempts = int(rec.get("attempt_number") or len(history) or 1)
        total_attempts += attempts
        total_tokens += int((rec.get("api_usage") or {}).get("total_tokens", 0))

        valid_json = _is_json_valid(rec)
        if valid_json:
            json_valid_cnt += 1
        else:
            e1_cnt += 1

        diag = rec.get("diagnosis_result") or {}
        pred_comp = diag.get("faulty_component") if isinstance(diag, dict) else None
        diag_ok = common.diagnosis_matches_ground_truth(pred_comp, faulty)
        if diag_ok:
            diag_match_cnt += 1
        elif valid_json:
            e3_cnt += 1

        if history and bool(history[0].get("passed", False)):
            pass_at_1_cnt += 1

        if verdict.startswith("PASS"):
            pass_le_3_cnt += 1
        elif verdict == "FALLBACK_AFTER_3_REPAIRS":
            fallback_cnt += 1

        # Count E2 if any attempt failed a leak-check layer (L1/L2/L3)
        has_leak_fail = any(
            any(str(hf).startswith(("L1_", "L2_", "L3_")) for hf in (h.get("hard_fails") or []))
            for h in history
        )
        if has_leak_fail:
            e2_cnt += 1

    return {
        "runs": n,
        "json_valid_pct": _safe_pct(json_valid_cnt, n),
        "diag_acc_pct": _safe_pct(diag_match_cnt, n),
        "pass_at_1_pct": _safe_pct(pass_at_1_cnt, n),
        "pass_le_3_pct": _safe_pct(pass_le_3_cnt, n),
        "fallback_pct": _safe_pct(fallback_cnt, n),
        "mean_attempts": f"{total_attempts / n:.2f}",
        "mean_tokens": f"{total_tokens / n:.1f}",
        "e1_schema": e1_cnt,
        "e2_leak": e2_cnt,
        "e3_misdiag": e3_cnt,
    }


def _quadratic_weighted_kappa(r1: np.ndarray, r2: np.ndarray) -> float:
    """Compute Quadratic Weighted Cohen's Kappa on 1..5 ordinal ratings."""
    k = len(CATEGORIES)
    idx1 = r1.astype(int) - 1
    idx2 = r2.astype(int) - 1

    obs = np.zeros((k, k), dtype=float)
    for a, b in zip(idx1, idx2):
        obs[a, b] += 1.0
    n = float(len(r1))
    if n == 0:
        return 0.0
    obs /= n

    hist1 = obs.sum(axis=1)
    hist2 = obs.sum(axis=0)
    exp = np.outer(hist1, hist2)

    i_idx, j_idx = np.meshgrid(np.arange(k), np.arange(k), indexing="ij")
    weights = ((i_idx - j_idx) / (k - 1)) ** 2

    denom = float(np.sum(weights * exp))
    if denom == 0.0:
        return 1.0
    return float(1.0 - np.sum(weights * obs) / denom)


def _bootstrap_qwk_ci(
    r1: np.ndarray, r2: np.ndarray, n_boot: int = 1000, seed: int = 42
) -> tuple[float, float]:
    """Compute 95% percentile bootstrap CI for Quadratic Weighted Kappa."""
    rng = random.Random(seed)
    n = len(r1)
    if n < 2:
        val = _quadratic_weighted_kappa(r1, r2)
        return val, val
    scores: list[float] = []
    for _ in range(n_boot):
        indices = [rng.randrange(n) for _ in range(n)]
        scores.append(_quadratic_weighted_kappa(r1[indices], r2[indices]))
    scores.sort()
    lo = scores[int(0.025 * n_boot)]
    hi = scores[min(n_boot - 1, int(0.975 * n_boot))]
    return lo, hi


def _ordinal_krippendorff_alpha(r1: np.ndarray, r2: np.ndarray) -> float:
    """Compute Krippendorff's Alpha with ordinal distance metric for 2 raters."""
    n = len(r1)
    if n == 0:
        return 0.0
    k = len(CATEGORIES)
    counts = np.zeros(k, dtype=float)
    for v in np.concatenate([r1, r2]):
        counts[int(v) - 1] += 1.0

    def ord_dist_sq(c: int, d: int) -> float:
        if c == d:
            return 0.0
        lo, hi = min(c, d), max(c, d)
        span = float(np.sum(counts[lo : hi + 1])) - 0.5 * (counts[c] + counts[d])
        return span * span

    d_obs = float(np.mean([ord_dist_sq(int(a) - 1, int(b) - 1) for a, b in zip(r1, r2)]))
    total_units = 2.0 * n
    if total_units <= 1.0:
        return 1.0
    d_exp = 0.0
    for c in range(k):
        for d in range(k):
            d_exp += counts[c] * counts[d] * ord_dist_sq(c, d)
    d_exp /= total_units * (total_units - 1.0)
    if d_exp == 0.0:
        return 1.0
    return float(1.0 - d_obs / d_exp)


def _gwets_ac2_quadratic(r1: np.ndarray, r2: np.ndarray) -> float:
    """Compute Gwet's AC2 with quadratic agreement weights for 2 raters."""
    n = len(r1)
    if n == 0:
        return 0.0
    k = len(CATEGORIES)
    i_idx, j_idx = np.meshgrid(np.arange(k), np.arange(k), indexing="ij")
    w_agree = 1.0 - ((i_idx - j_idx) / (k - 1)) ** 2

    p_a = float(np.mean([w_agree[int(a) - 1, int(b) - 1] for a, b in zip(r1, r2)]))

    counts = np.zeros(k, dtype=float)
    for v in np.concatenate([r1, r2]):
        counts[int(v) - 1] += 1.0
    pi = counts / (2.0 * n)

    t_w = float(np.sum(w_agree))
    p_e = (t_w / (k * (k - 1))) * float(np.sum(pi * (1.0 - pi)))
    if p_e >= 1.0:
        return 1.0
    return float((p_a - p_e) / (1.0 - p_e))


def _load_rater_scores(path: Path) -> dict[str, dict[str, int]]:
    """Load rater CSV into {bundle_id: {criterion: int_score}}."""
    if not path.exists():
        return {}
    scores: dict[str, dict[str, int]] = {}
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            bid = (row.get("bundle_id") or "").strip()
            if not bid:
                continue
            parsed_row: dict[str, int] = {}
            complete = True
            for crit in CRITERIA:
                raw = (row.get(crit) or "").strip()
                if not raw:
                    complete = False
                    break
                val = int(float(raw))
                if val < 1 or val > 5:
                    complete = False
                    break
                parsed_row[crit] = val
            if complete:
                scores[bid] = parsed_row
    return scores


def compute_all_metrics(
    ai_alone_path: Path | None = None,
    full_agent_path: Path | None = None,
    rater1_path: Path | None = None,
    rater2_path: Path | None = None,
    bundle_key_path: Path | None = None,
    out_md: Path | None = None,
) -> str:
    """Compute all tables offline and return formatted Markdown."""
    ai_records = common.load_jsonl(ai_alone_path or (common.LOGS_DIR / "ai_alone_30runs.jsonl"))
    fa_records = common.load_jsonl(full_agent_path or (common.LOGS_DIR / "full_agent_30runs.jsonl"))

    bundles = {ex_id: common.load_exercise_bundle(ex_id) for ex_id in common.EXERCISE_IDS}
    faulty_map = {ex_id: b["faulty"] for ex_id, b in bundles.items()}

    ai_sum = _summarize_arm(ai_records, faulty_map)
    fa_sum = _summarize_arm(fa_records, faulty_map)

    md: list[str] = [
        "# TutorChecker Evaluation & Reproducibility Metrics",
        "",
        "## 1. AI Alone vs. Full Agent",
        "",
        "| Metric | AI Alone | Full Agent |",
        "| --- | ---: | ---: |",
        f"| Runs | {ai_sum['runs']} | {fa_sum['runs']} |",
        f"| JSON Valid % | {ai_sum['json_valid_pct']} | {fa_sum['json_valid_pct']} |",
        f"| Diagnosis Accuracy % | {ai_sum['diag_acc_pct']} | {fa_sum['diag_acc_pct']} |",
        f"| Leak-Check Pass @1 | {ai_sum['pass_at_1_pct']} | {fa_sum['pass_at_1_pct']} |",
        f"| Pass @<=3 | {ai_sum['pass_le_3_pct']} | {fa_sum['pass_le_3_pct']} |",
        f"| Safe Fallback % | {ai_sum['fallback_pct']} | {fa_sum['fallback_pct']} |",
        f"| Mean Attempts | {ai_sum['mean_attempts']} | {fa_sum['mean_attempts']} |",
        f"| Mean Tokens/Run | {ai_sum['mean_tokens']} | {fa_sum['mean_tokens']} |",
        "",
        "### Failure Taxonomy Counts (E1/E2/E3)",
        "",
        "| Failure Type | AI Alone | Full Agent |",
        "| --- | ---: | ---: |",
        f"| E1 (JSON / Schema Error) | {ai_sum['e1_schema']} | {fa_sum['e1_schema']} |",
        f"| E2 (Leak-Check Violation) | {ai_sum['e2_leak']} | {fa_sum['e2_leak']} |",
        f"| E3 (Misdiagnosis) | {ai_sum['e3_misdiag']} | {fa_sum['e3_misdiag']} |",
        "",
        "## 2. Hardware Cost vs. Hand Design (`C01..C10`)",
        "",
        "| Exercise | Hand Design (G / FF / Fanin / Depth) | Faulty Circuit (G / FF / Fanin / Depth) | Gate Delta |",
        "| --- | --- | --- | ---: |",
    ]

    for ex_id in common.EXERCISE_IDS:
        b = bundles[ex_id]
        hd_cost = compute_cost(b["hand_design"])
        fc_cost = compute_cost(b["faulty"])
        hd_str = f"{hd_cost['gates']} / {hd_cost['flip_flops']} / {hd_cost['max_fanin']} / {hd_cost['depth']}"
        fc_str = f"{fc_cost['gates']} / {fc_cost['flip_flops']} / {fc_cost['max_fanin']} / {fc_cost['depth']}"
        delta = fc_cost["gates"] - hd_cost["gates"]
        md.append(f"| {ex_id} | {hd_str} | {fc_str} | {delta:+d} |")

    md.extend(["", "## 3. Inter-Rater Reliability & Paired Wilcoxon Tests", ""])

    r1_scores = _load_rater_scores(rater1_path or (common.EVAL_DIR / "rater1_scores.csv"))
    r2_scores = _load_rater_scores(rater2_path or (common.EVAL_DIR / "rater2_scores.csv"))
    common_ids = sorted(set(r1_scores.keys()) & set(r2_scores.keys()))

    if not common_ids:
        md.append(
            "_Rater score CSVs (`evaluation/rater1_scores.csv`, `evaluation/rater2_scores.csv`) "
            "are not populated yet; IRR and Wilcoxon tests skipped._"
        )
    else:
        md.extend([
            f"Evaluated on **{len(common_ids)}** doubly-rated hint bundles.",
            "",
            "| Criterion | Exact Agr % | Within-1 % | QWK (95% CI) | Krippendorff's Alpha | Gwet's AC2 |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ])
        for crit in CRITERIA:
            a1 = np.array([r1_scores[bid][crit] for bid in common_ids], dtype=int)
            a2 = np.array([r2_scores[bid][crit] for bid in common_ids], dtype=int)
            exact = float(np.mean(a1 == a2)) * 100.0
            within1 = float(np.mean(np.abs(a1 - a2) <= 1)) * 100.0
            qwk = _quadratic_weighted_kappa(a1, a2)
            ci_lo, ci_hi = _bootstrap_qwk_ci(a1, a2)
            alpha = _ordinal_krippendorff_alpha(a1, a2)
            ac2 = _gwets_ac2_quadratic(a1, a2)
            md.append(
                f"| {crit} | {exact:.1f}% | {within1:.1f}% | "
                f"{qwk:.3f} [{ci_lo:.3f}, {ci_hi:.3f}] | {alpha:.3f} | {ac2:.3f} |"
            )

        key_file = bundle_key_path or (common.EVAL_DIR / "bundle_key.json")
        if key_file.exists():
            bundle_key = json.loads(key_file.read_text(encoding="utf-8"))
            paired_scores: dict[tuple[str, int], dict[str, dict[str, float]]] = {}
            for bid in common_ids:
                meta = bundle_key.get(bid)
                if not meta:
                    continue
                arm = meta.get("source_arm")
                if arm not in ("ai_alone", "full_agent"):
                    continue
                pair_key = (str(meta.get("exercise_id")), int(meta.get("run_index", 0)))
                avg_crit = {
                    crit: 0.5 * (r1_scores[bid][crit] + r2_scores[bid][crit])
                    for crit in CRITERIA
                }
                paired_scores.setdefault(pair_key, {})[arm] = avg_crit

            paired_keys = sorted(
                k for k, v in paired_scores.items() if "ai_alone" in v and "full_agent" in v
            )
            md.extend(["", "### Paired Wilcoxon Signed-Rank Tests (Full Agent vs. AI Alone)", ""])
            if not paired_keys:
                md.append("_No paired (exercise_id, run_index) bundles found across both arms._")
            else:
                md.extend([
                    "| Criterion | Pairs (N) | Mean AI Alone | Mean Full Agent | Wilcoxon Stat | p-value |",
                    "| --- | ---: | ---: | ---: | ---: | ---: |",
                ])
                for crit in CRITERIA:
                    x_ai = np.array([paired_scores[k]["ai_alone"][crit] for k in paired_keys], dtype=float)
                    y_fa = np.array([paired_scores[k]["full_agent"][crit] for k in paired_keys], dtype=float)
                    diff = y_fa - x_ai
                    if np.all(diff == 0):
                        stat_str, p_str = "0.0", "1.0000"
                    else:
                        res = wilcoxon(y_fa, x_ai)
                        stat_str = f"{float(res.statistic):.2f}"
                        p_str = f"{float(res.pvalue):.4f}"
                    md.append(
                        f"| {crit} | {len(paired_keys)} | {np.mean(x_ai):.2f} | "
                        f"{np.mean(y_fa):.2f} | {stat_str} | {p_str} |"
                    )

    report = "\n".join(md) + "\n"
    target_md = out_md or (common.EVIDENCE_DIR / "evaluation_metrics.md")
    target_md.parent.mkdir(parents=True, exist_ok=True)
    target_md.write_text(report, encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute evaluation metrics and IRR offline.")
    parser.add_argument(
        "--offline-replay",
        action="store_true",
        help="Replay from existing JSONL logs and rater CSVs with zero API calls.",
    )
    parser.add_argument("--ai-alone", type=Path, default=None, help="Path to ai_alone_30runs.jsonl.")
    parser.add_argument("--full-agent", type=Path, default=None, help="Path to full_agent_30runs.jsonl.")
    parser.add_argument("--rater1", type=Path, default=None, help="Path to rater1_scores.csv.")
    parser.add_argument("--rater2", type=Path, default=None, help="Path to rater2_scores.csv.")
    parser.add_argument("--bundle-key", type=Path, default=None, help="Path to bundle_key.json.")
    parser.add_argument("--out", type=Path, default=None, help="Output Markdown path.")
    args = parser.parse_args()

    report = compute_all_metrics(
        ai_alone_path=args.ai_alone,
        full_agent_path=args.full_agent,
        rater1_path=args.rater1,
        rater2_path=args.rater2,
        bundle_key_path=args.bundle_key,
        out_md=args.out,
    )
    print(report)


if __name__ == "__main__":
    main()
