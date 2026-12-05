# PS 17: TutorChecker — Neuro-Symbolic Digital Logic Tutor

TutorChecker is a 3rd-semester Electronics and Communication Engineering (ECE) neuro-symbolic tutoring agent for introductory Digital Logic Design across four circuit families:
- **Decoders**
- **Encoders**
- **Multiplexers**
- **Finite-State Machines (FSMs) & Counters**

> **Zero-HDL Constraint:** No Verilog, SystemVerilog, or VHDL is used anywhere in this repository. All circuits are represented and simulated using **Python gate-level netlists and state transition tables**.

---

## Environment & Installation

- **Verified Python Version:** `Python 3.14.6` (tested on Windows)
- **Working Directory:** `ps17--TutorChecker/`

```bash
cd ps17--TutorChecker
pip install -r requirements.txt
```

Configure your LLM provider (for live runs) by copying `.env.example` to `.env`:

```bash
cp .env.example .env
```

Set `LLM_PROVIDER` (`openai`, `gemini`, or `mock`), `LLM_API_KEY`, `LLM_MODEL_NAME`, and `LLM_MODEL_VERSION` in `.env`.

---

## Single-Command Live CLI

Run TutorChecker interactively on any exercise (`C01`–`C10`) to verify the faulty circuit, view the minimal failing case, and step through leak-checked progressive hints:

```bash
python -m agent.cli --exercise C04
```

To run the exact same CLI pipeline offline without an API key using the deterministic mock LLM:

```bash
python -m agent.cli --exercise C04 --mock
```

Optional flags: `--circuit path/to/student.json`, `--student-id <id>`, `--log-path logs/cli_run.jsonl`.

---

## Peer Reproducibility (`--offline-replay`)

All experimental results can be reproduced with **zero API calls** from the immutable JSONL run logs in `logs/`:

```bash
python experiments/compute_metrics_and_irr.py --offline-replay
```

This replays `logs/ai_alone_30runs.jsonl` and `logs/full_agent_30runs.jsonl` (plus rater CSVs in `evaluation/` when present), computes hardware cost deltas (`C01`–`C10`), and writes the report to `verification_evidence/evaluation_metrics.md`.

### Additional Offline Verification Commands

```bash
# Run full unit & integration test suite
python -m pytest

# Validate all circuit_bank specs, hand designs, and faulty circuits against JSON schemas
python check_schemas.py

# Run deterministic KC-BKT escalation simulation (zero API calls)
python experiments/run_bkt_simulation.py
```

---

## Repository Structure

- `simulator/`: Gate-level Python simulator, structural DAG validator, and hardware cost counter
- `reference_models/`: Hand-written Python reference models (`C01`–`C10`, 0% AI)
- `testers/`: Exhaustive combinational ($2^n$) and sequential (BFS length $\le 8$) testers (0% AI)
- `circuit_bank/`: Exercise specs, hand designs, faulty circuits, JSON schemas, and instructor hints
- `leak_checker/`: Deterministic 4-layer Hint-Leak Check (`docs/anti_leak_rules.md`)
- `agent/`: LLM client, prompts, 3-attempt repair loop orchestrator, KC-BKT adapter, and interactive CLI
- `experiments/`: Baseline/full-agent runners, BKT simulation, blinded export, and `--offline-replay` metrics
- `logs/`: Immutable JSONL run logs
- `evaluation/`: Blinded rating packets and rater key
- `verification_evidence/`: Evaluation metrics, BKT simulation output, and leak-checker calibration receipts
- `docs/`: Anti-leak rules, literature review, IEEE paper draft, AI use declaration, and individual contributions
