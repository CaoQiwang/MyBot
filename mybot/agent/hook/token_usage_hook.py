"""Hook that tracks token consumption per iteration and displays a summary."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from mybot.agent.hook.hook import AgentHook, AgentHookContext

logger = logging.getLogger(__name__)


@dataclass
class IterationUsage:
    """Token usage snapshot for a single iteration."""
    iteration: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class TokenUsageHook(AgentHook):
    """Accumulates token usage from every iteration and logs a summary.

    After each iteration the hook reads ``context.usage`` (populated by
    the agent loop from ``LLMResponse.usage``) and stores a per-iteration
    record.  A human-readable ``summary()`` is available after the run.
    """

    __slots__ = ("records",)

    def __init__(self) -> None:
        self.records: list[IterationUsage] = []

    async def after_iteration(self, context: AgentHookContext) -> None:
        usage = context.usage
        rec = IterationUsage(
            iteration=context.iteration,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
        )
        self.records.append(rec)
        logger.debug(
            "Iteration %d tokens — prompt: %d, completion: %d, total: %d",
            rec.iteration,
            rec.prompt_tokens,
            rec.completion_tokens,
            rec.total_tokens,
        )

    # ---- aggregate helpers ------------------------------------------------

    @property
    def total_prompt_tokens(self) -> int:
        return sum(r.prompt_tokens for r in self.records)

    @property
    def total_completion_tokens(self) -> int:
        return sum(r.completion_tokens for r in self.records)

    @property
    def total_tokens(self) -> int:
        return sum(r.total_tokens for r in self.records)

    def summary(self) -> str:
        """Return a human-readable token usage summary."""
        if not self.records:
            return "No token usage recorded."
        lines: list[str] = []
        for r in self.records:
            lines.append(
                f"  Iteration {r.iteration}: "
                f"prompt={r.prompt_tokens}, completion={r.completion_tokens}, "
                f"total={r.total_tokens}"
            )
        lines.append(
            f"  Total: prompt={self.total_prompt_tokens}, "
            f"completion={self.total_completion_tokens}, "
            f"total={self.total_tokens} "
            f"({len(self.records)} iterations)"
        )
        return "\n".join(lines)
