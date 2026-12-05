# Responsible AI Use Declaration (IEEE-Compliant)

**Project:** PS 17 — TutorChecker: Neuro-Symbolic Tutor-Checker Agent for Digital Logic Design  
**Course / Term:** 3rd-Semester Electronics and Communication Engineering (ECE) Mini-Project  

---

## 1. AI Model(s) and Version(s) Used
- **Runtime Tutoring LLM (Configurable via `agent/llm_client.py`):**
  - OpenAI API (`openai==2.44.0`, model & version logged per run in `logs/*.jsonl`, e.g., `gpt-4o-mini` / `mock-tutor v1.0` for offline deterministic testing)
  - Google Gemini API (`google-genai==2.14.0`, model & version logged per run)
- **Development Assistance:** AI coding assistants were used *only* for boilerplate scaffolding, documentation formatting, and test-harness drafting outside the deterministic reference-oracle core.

## 2. Exact Purpose and Scope of AI Use
- **Runtime Scope:** The LLM is used strictly to generate structured 3-tier pedagogical hints (`level_1_nudge`, `level_2_location`, `level_3_explanation`) and root-cause misconception diagnoses *after* the deterministic tester identifies a minimal failing input vector or FSM sequence.
- **Documentation & Scaffolding Scope:** Assisting with LaTeX formatting (`docs/paper_draft.tex`), Markdown tables, and unit-test boilerplate.

## 3. Certification of 0% AI in Core Reference Models and Testers
We hereby certify that **0% AI-generated code and 0% runtime AI calls** are used in:
- **`reference_models/`** (`reference_models/models.py`): All 10 golden reference functions (`C01`–`C10`) are hand-written in pure Python by the team based on standard digital-logic truth tables and FSM specifications.
- **`testers/`** (`testers/exhaustive_tester.py`): Exhaustive $2^n$ combinational verification and BFS (length $\le 8$) sequential verification are 100% deterministic Python algorithms.
- **`simulator/`** & **`leak_checker/`**: Gate-level simulation, structural validation, hardware cost counting, and the 4-layer Hint-Leak Check are 100% deterministic with zero LLM involvement.

## 4. Verification and Reproducibility Method
- **Automated Test Suite (`pytest`):** All deterministic components are verified by `tests/test_simulator.py`, `tests/test_leak_checker.py` (30 adversarial leak-check unit tests), and `tests/test_agent_mock.py`.
- **Schema & Oracle Checks:** `check_schemas.py` validates every exercise spec, hand design, and faulty circuit against `SCHEMA_COMBINATIONAL.json` and `SCHEMA_SEQUENTIAL.json`.
- **Offline Peer Reproducibility:** All 30-run experimental logs (`logs/ai_alone_30runs.jsonl`, `logs/full_agent_30runs.jsonl`) are preserved immutably and can be re-evaluated with zero API calls via:
  ```bash
  python experiments/compute_metrics_and_irr.py --offline-replay
  ```

## 5. Human Oversight and Accountability
All team members have inspected, executed, and verified the reference models, exhaustive testers, leak-check thresholds, and experimental outputs. The team assumes full academic and technical responsibility for all code, results, and claims in this repository.

---

## Team Sign-Off

| # | Team Member Name | Roll / Student ID | Signature | Date |
| --- | --- | --- | --- | --- |
| 1 | `[Member 1 Name]` | `[Roll Number 1]` | `_________________` | `YYYY-MM-DD` |
| 2 | `[Member 2 Name]` | `[Roll Number 2]` | `_________________` | `YYYY-MM-DD` |
| 3 | `[Member 3 Name]` | `[Roll Number 3]` | `_________________` | `YYYY-MM-DD` |
| 4 | `[Member 4 Name]` | `[Roll Number 4]` | `_________________` | `YYYY-MM-DD` |
