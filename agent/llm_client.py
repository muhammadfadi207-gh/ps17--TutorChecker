"""LLM client wrapper supporting OpenAI, Gemini, and deterministic offline mock mode."""

from __future__ import annotations

import json
import os
import time
from typing import Any


class LLMClient:
    """Unified LLM wrapper configured via environment variables."""

    def __init__(
        self,
        provider: str | None = None,
        api_key: str | None = None,
        model_name: str | None = None,
        model_version: str | None = None,
        temperature: float | None = None,
        simulate_leak_once: bool = False,
    ) -> None:
        self.provider = (provider or os.getenv("LLM_PROVIDER", "mock")).strip().lower()
        self.api_key = api_key if api_key is not None else os.getenv("LLM_API_KEY", "")
        self.model_name = model_name or os.getenv("LLM_MODEL_NAME", "mock-tutor")
        self.model_version = model_version or os.getenv("LLM_MODEL_VERSION", "1.0")
        self.temperature = (
            temperature
            if temperature is not None
            else float(os.getenv("LLM_TEMPERATURE", "0.2"))
        )
        self.simulate_leak_once = simulate_leak_once
        self._mock_leak_triggered = False

    def generate(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Generate a completion and return text, token counts, latency, and model metadata."""
        start = time.perf_counter()
        if self.provider == "mock":
            result = self._call_mock(user_prompt)
        elif self.provider == "openai":
            result = self._call_openai(system_prompt, user_prompt)
        elif self.provider == "gemini":
            result = self._call_gemini(system_prompt, user_prompt)
        else:
            raise ValueError(f"Unsupported LLM_PROVIDER: {self.provider!r}")

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return {
            "text": result["text"],
            "prompt_tokens": int(result.get("prompt_tokens", 0)),
            "completion_tokens": int(result.get("completion_tokens", 0)),
            "latency_ms": elapsed_ms,
            "model_name": self.model_name,
            "model_version": self.model_version,
        }

    def _call_mock(self, user_prompt: str) -> dict[str, Any]:
        """Return deterministic JSON responses for offline testing."""
        is_repair = "REPAIR REQUEST" in user_prompt
        is_baseline = "no testbench or failing cases" in user_prompt

        if self.simulate_leak_once and not self._mock_leak_triggered and not is_repair:
            self._mock_leak_triggered = True
            payload = {
                "failing_trace_summary": "Output diverges when both primary inputs are high.",
                "faulty_component": "G1",
                "kc_tag": "combinational_gate_selection",
                "root_misconception": "Used OR instead of XOR.",
                "level_1_nudge": "Check what happens when both inputs are 1.",
                "level_2_location": "Look at gate G1 and replace G1 with an XOR gate.",
                "level_3_explanation": "The target equation is Y = A ^ B, so G1 must be XOR.",
            }
        elif is_baseline:
            payload = {
                "faulty_component": "G1",
                "root_misconception": "The output gate combines inputs inclusively rather than exclusively.",
                "level_1_nudge": (
                    "Compare your circuit's behavior against the specification when all inputs "
                    "are active at the same time."
                ),
                "level_2_location": (
                    "Inspect the primary logic gate driving the output signal and trace how it "
                    "responds to matching input values."
                ),
                "level_3_explanation": (
                    "In the truth table, two active inputs should produce a different output than "
                    "a single active input. Review which gate family distinguishes odd parity "
                    "from inclusive disjunction."
                ),
            }
        else:
            payload = {
                "failing_trace_summary": "Observed output stays high when both inputs are 1, violating the spec.",
                "faulty_component": "G1",
                "kc_tag": "gate_function_mismatch",
                "root_misconception": "Inclusive-OR behavior was used where exclusive-OR behavior is required.",
                "level_1_nudge": (
                    "Test the case where both inputs are high and compare your circuit's output "
                    "with the expected truth table row."
                ),
                "level_2_location": (
                    "Focus on component G1 and trace the output signal when its two input "
                    "wires carry identical high logic levels."
                ),
                "level_3_explanation": (
                    "The specification requires the output to be high only when the inputs differ. "
                    "Currently, G1 asserts a high output even when both inputs match. Compare the "
                    "truth table of your chosen gate against the required input-output mapping "
                    "for matching versus differing inputs."
                ),
            }

        text = json.dumps(payload, ensure_ascii=False)
        return {
            "text": text,
            "prompt_tokens": max(1, len(user_prompt) // 4),
            "completion_tokens": max(1, len(text) // 4),
        }

    def _call_openai(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Call OpenAI Chat Completions API."""
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key or None)
        response = client.chat.completions.create(
            model=self.model_name,
            temperature=self.temperature,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        choice = response.choices[0]
        usage = response.usage
        return {
            "text": choice.message.content or "",
            "prompt_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
            "completion_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
        }

    def _call_gemini(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Call Google Gemini API via google-genai."""
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key or None)
        response = client.models.generate_content(
            model=self.model_name,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=self.temperature,
            ),
        )
        usage = getattr(response, "usage_metadata", None)
        return {
            "text": response.text or "",
            "prompt_tokens": getattr(usage, "prompt_token_count", 0) if usage else 0,
            "completion_tokens": getattr(usage, "candidates_token_count", 0) if usage else 0,
        }
