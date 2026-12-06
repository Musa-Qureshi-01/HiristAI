"""Loop, idle, and stuck-state guard (adapted from AIHawk _Watch & _stuck in apply.py)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from hirest_ai import AIGateway, ModelTier
from hirest_browser.upstream.aihawk.adapted.constants import (
    IDLE_STOP,
    LOOP_CHECK_AFTER,
    LOOP_CHECK_CALLS,
    LOOP_CHECK_EVERY,
    LOOP_CHECK_SURE,
    LOOP_CHECK_SYSTEM,
    LOOP_CYCLE,
    LOOP_STOP,
    LOOP_WARN,
    LoopCheckVerdict,
)


def detect_call_cycle_repeats(history: list[str], *, max_cycle: int = LOOP_CYCLE) -> int:
    """Count consecutive repeats of a trailing call-fingerprint cycle of length 1..max_cycle."""
    n = len(history)
    if n < 2:
        return 0
    best = 0
    for cycle_len in range(1, min(max_cycle, n // 2) + 1):
        pattern = history[-cycle_len:]
        repeats = 1
        pos = n - 2 * cycle_len
        while pos >= 0 and history[pos : pos + cycle_len] == pattern:
            repeats += 1
            pos -= cycle_len
        if repeats > best:
            best = repeats
    return best


@dataclass
class LoopGuard:
    """Tracks tool-call fingerprints and idle turns to prevent infinite agent loops."""

    gateway: AIGateway | None = None
    judge_tier: ModelTier = ModelTier.FAST
    fingerprints: list[str] = field(default_factory=list)
    call_log: list[dict[str, str]] = field(default_factory=list)
    idle_turns: int = 0
    turns: int = 0
    warned_cycle: bool = False

    def note_idle_turn(self) -> str | None:
        """Record a turn with no tool calls; return stop reason if IDLE_STOP reached."""
        self.idle_turns += 1
        if self.idle_turns >= IDLE_STOP:
            return f"Agent produced {self.idle_turns} consecutive turns without tool calls."
        return None

    def note_tool_call(self, name: str, args: dict[str, Any], result_text: str) -> tuple[str | None, str | None]:
        """Record one tool call + outcome. Returns (warning_msg, hard_stop_reason)."""
        self.idle_turns = 0
        self.turns += 1

        digest_src = json.dumps({"tool": name, "args": args, "res": result_text[:200]}, sort_keys=True)
        fp = hashlib.sha256(digest_src.encode("utf-8", errors="ignore")).hexdigest()[:16]
        self.fingerprints.append(fp)
        self.call_log.append(
            {
                "tool": name,
                "args": json.dumps(args, ensure_ascii=False)[:200],
                "result": result_text[:250],
            }
        )

        repeats = detect_call_cycle_repeats(self.fingerprints)
        if repeats >= LOOP_STOP:
            return None, f"Repeated identical action cycle {repeats} times without progress."
        warning: str | None = None
        if repeats >= LOOP_WARN and not self.warned_cycle:
            self.warned_cycle = True
            warning = (
                "Warning: you have repeated the same browser action cycle 3 times with identical results. "
                "Try a different selector, scroll, or call finish_form(status='blocked')."
            )

        if (
            self.gateway is not None
            and self.turns >= LOOP_CHECK_AFTER
            and self.turns % LOOP_CHECK_EVERY == 0
        ):
            verdict = self._run_stuck_judge()
            if verdict and verdict.stuck and verdict.confidence >= LOOP_CHECK_SURE:
                return warning, f"LLM stuck judge ({verdict.confidence:.2f}): {verdict.reason}"

        return warning, None

    def _run_stuck_judge(self) -> LoopCheckVerdict | None:
        if self.gateway is None:
            return None
        recent = self.call_log[-LOOP_CHECK_CALLS:]
        prompt = json.dumps(recent, ensure_ascii=False, indent=2)
        try:
            resp = self.gateway.run_structured(
                prompt=prompt,
                response_schema=LoopCheckVerdict,
                system_prompt=LOOP_CHECK_SYSTEM,
                tier=self.judge_tier,
                temperature=0.0,
                max_tokens=256,
            )
            return resp.data
        except Exception:
            return None
