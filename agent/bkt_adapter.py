"""Knowledge-Component Bayesian Knowledge Tracing (KC-BKT) adapter."""

from __future__ import annotations

import json
from pathlib import Path

KC_TAGS: tuple[str, ...] = (
    "KC1_Enable_Control",
    "KC2_Gate_Polarity",
    "KC3_Shared_Logic_Reuse",
    "KC4_Carry_Propagation",
    "KC5_Priority_Encoding",
    "KC6_Sequential_State_Transitions",
)

P_L0 = 0.50
P_T = 0.10
P_G = 0.10
P_S = 0.15
ESCALATION_THRESHOLD = 0.20


class BKTAdapter:
    """Tracks per-student, per-KC mastery probabilities with JSON persistence."""

    def __init__(
        self,
        state_path: str | Path | None = None,
        p_l0: float = P_L0,
        p_t: float = P_T,
        p_g: float = P_G,
        p_s: float = P_S,
        escalation_threshold: float = ESCALATION_THRESHOLD,
    ) -> None:
        self.state_path = Path(state_path) if state_path is not None else None
        self.p_l0 = p_l0
        self.p_t = p_t
        self.p_g = p_g
        self.p_s = p_s
        self.escalation_threshold = escalation_threshold
        self._state: dict[str, dict[str, float]] = {}
        if self.state_path is not None and self.state_path.exists():
            self.load_state()

    def load_state(self) -> None:
        """Load mastery state from JSON file if it exists."""
        if self.state_path is None or not self.state_path.exists():
            return
        with self.state_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            self._state = {
                str(sid): {str(kc): float(val) for kc, val in kcs.items()}
                for sid, kcs in data.items()
                if isinstance(kcs, dict)
            }

    def save_state(self) -> None:
        """Persist mastery state to JSON file if state_path is configured."""
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        with self.state_path.open("w", encoding="utf-8") as fh:
            json.dump(self._state, fh, indent=2, ensure_ascii=False)

    def get_mastery(self, student_id: str, kc_tag: str) -> float:
        """Return current P(L) for (student_id, kc_tag), defaulting to P_L0."""
        student_kcs = self._state.get(student_id)
        if student_kcs is None or kc_tag not in student_kcs:
            return self.p_l0
        return float(student_kcs[kc_tag])

    def update(self, student_id: str, kc_tag: str, passed: bool) -> float:
        """Update P(L) after an observation and persist state."""
        p_l = self.get_mastery(student_id, kc_tag)

        if passed:
            num = p_l * (1.0 - self.p_s)
            den = num + (1.0 - p_l) * self.p_g
        else:
            num = p_l * self.p_s
            den = num + (1.0 - p_l) * (1.0 - self.p_g)

        p_l_given_obs = num / den if den > 0.0 else p_l
        p_l_next = p_l_given_obs + (1.0 - p_l_given_obs) * self.p_t
        p_l_next = max(0.0, min(1.0, p_l_next))

        if student_id not in self._state:
            self._state[student_id] = {tag: self.p_l0 for tag in KC_TAGS}
        self._state[student_id][kc_tag] = p_l_next
        self.save_state()
        return p_l_next

    def get_start_level(self, student_id: str, kc_tag: str) -> int:
        """Return 2 if P(L) < escalation_threshold else 1; never returns 3."""
        p_l = self.get_mastery(student_id, kc_tag)
        return 2 if p_l < self.escalation_threshold else 1
