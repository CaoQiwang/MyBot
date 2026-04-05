"""Hook that records wall-clock timing for each agent iteration."""

from __future__ import annotations

import logging
import time

from mybot.agent.hook.hook import AgentHook, AgentHookContext

logger = logging.getLogger(__name__)


class IterationTimingHook(AgentHook):
    """Measures elapsed time per iteration and logs a summary.

    Timing starts in ``before_iteration`` and ends in ``after_iteration``.
    Each measurement is kept in ``durations`` so callers can inspect
    the full history after the run completes.
    """

    __slots__ = ("_start", "durations")

    def __init__(self) -> None:
        self._start: float | None = None
        self.durations: list[float] = []

    async def before_iteration(self, context: AgentHookContext) -> None:
        self._start = time.perf_counter()

    async def after_iteration(self, context: AgentHookContext) -> None:
        if self._start is None:
            return
        elapsed = time.perf_counter() - self._start
        self.durations.append(elapsed)
        logger.debug(
            "Iteration %d finished in %.3fs (total: %.3fs)",
            context.iteration,
            elapsed,
            sum(self.durations),
        )
        self._start = None

    def summary(self) -> str:
        """Return a human-readable timing summary."""
        if not self.durations:
            return "No iterations recorded."
        total = sum(self.durations)
        lines = [f"  Iteration {i + 1}: {d:.2f}s" for i, d in enumerate(self.durations)]
        lines.append(f"  Total: {total:.2f}s ({len(self.durations)} iterations)")
        return "\n".join(lines)
