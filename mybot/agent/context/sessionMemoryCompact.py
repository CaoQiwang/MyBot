"""Session memory compactor — async background memory extraction.

Uses a ``MemoryExtractorAgent`` (fork agent) to distil conversation history
into a structured memory summary.  The extraction runs as an ``asyncio.Task``
so it never blocks the main agent loop.  The latest summary is available via
``get_memory_block()`` for injection into the system prompt.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from mybot.agent.fork_agent.memory_extractor import MemoryExtractorAgent
from mybot.provider import OpenAIProvider

logger = logging.getLogger(__name__)

# Minimum number of user messages before first extraction
_MIN_TURNS_FOR_EXTRACTION = 3
# Re-extract every N new user messages after the first extraction
_EXTRACT_INTERVAL = 3


class SessionMemoryCompact:
    """Manages asynchronous session-memory extraction.

    Lifecycle:
        1. After each turn in the main loop, call ``maybe_extract(history)``.
        2. If the criteria are met **and** no extraction is already running,
           a background ``asyncio.Task`` is spawned.
        3. When the task finishes the summary is stored internally.
        4. Call ``get_memory_block()`` at context-build time to get the latest
           summary string (or ``""`` if none yet).
    """

    def __init__(
        self,
        provider: OpenAIProvider,
        workspace: Path,
        *,
        model: str | None = None,
        min_turns: int = _MIN_TURNS_FOR_EXTRACTION,
        extract_interval: int = _EXTRACT_INTERVAL,
    ):
        self._agent = MemoryExtractorAgent(
            provider, workspace, model=model,
        )
        self._min_turns = min_turns
        self._extract_interval = extract_interval

        self._memory: str = ""
        self._task: asyncio.Task[str] | None = None
        self._last_extracted_turn: int = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_memory_block(self) -> tuple[str, bool]:
        """Return the latest memory summary and whether new memory was just collected.

        Returns:
            (memory_text, newly_collected) — ``newly_collected`` is True only
            when a background task result was harvested in this call.
        """
        collected = self._collect_result()
        return self._memory, collected

    def maybe_extract(self, history: list[dict[str, Any]]) -> bool:
        """Kick off a background extraction if criteria are met.

        Returns True if a new extraction task was started.

        Safe to call on every turn — it short-circuits quickly when
        extraction is unnecessary or already in progress.
        """
        self._collect_result()

        user_turn_count = sum(1 for m in history if m.get("role") == "user")

        if user_turn_count < self._min_turns:
            return False

        if self._last_extracted_turn > 0 and (
            user_turn_count - self._last_extracted_turn < self._extract_interval
        ):
            return False

        if self._task is not None and not self._task.done():
            return False  # extraction already running

        self._last_extracted_turn = user_turn_count
        self._task = asyncio.create_task(
            self._run_extraction(history),
            name="session-memory-extract",
        )
        return True

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    async def _run_extraction(self, history: list[dict[str, Any]]) -> str:
        """Build a user message from *history* and run the fork agent."""
        conversation_text = self._format_history(history)

        user_msg_parts: list[str] = []
        if self._memory:
            user_msg_parts.append(
                f"<existing_memory>\n{self._memory}\n</existing_memory>\n"
            )
        user_msg_parts.append(
            f"<conversation>\n{conversation_text}\n</conversation>\n\n"
            "Please produce an updated session memory summary."
        )

        try:
            result = await self._agent.run("\n".join(user_msg_parts))
            logger.debug("Memory extraction completed (%d chars)", len(result))
            return result
        except Exception:
            logger.exception("Memory extraction failed")
            return self._memory  # keep old memory on failure

    def _collect_result(self) -> bool:
        """If the background task is done, harvest its result.

        Returns True if a new result was collected.
        """
        if self._task is not None and self._task.done():
            try:
                self._memory = self._task.result()
            except Exception:
                logger.exception("Memory extraction task raised")
                return False
            finally:
                self._task = None
            return True
        return False

    @staticmethod
    def _format_history(history: list[dict[str, Any]]) -> str:
        """Render history into a simple text block for the extractor."""
        lines: list[str] = []
        for msg in history:
            role = msg.get("role", "unknown")
            content = msg.get("content") or ""
            if role == "tool":
                name = msg.get("name", "tool")
                # Truncate long tool outputs to save tokens
                if len(content) > 500:
                    content = content[:500] + " …(truncated)"
                lines.append(f"[tool:{name}] {content}")
            elif role == "assistant":
                # Skip pure tool-call assistant messages with no text
                if content:
                    lines.append(f"[assistant] {content}")
            elif role == "user":
                lines.append(f"[user] {content}")
        return "\n".join(lines)