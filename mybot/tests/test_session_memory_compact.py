"""Tests for SessionMemoryCompact — multi-turn memory extraction.

Run with:  python -m pytest mybot/tests/test_session_memory_compact.py -v
"""

from __future__ import annotations

import asyncio
import functools
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

from mybot.agent.context.sessionMemoryCompact import SessionMemoryCompact
from mybot.provider import OpenAIProvider


def async_test(coro_func):
    """Decorator to run an async test function in a new event loop (no pytest-asyncio needed)."""
    @functools.wraps(coro_func)
    def wrapper(*args, **kwargs):
        asyncio.run(coro_func(*args, **kwargs))
    return wrapper

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

FAKE_MEMORY_SUMMARY = """\
### User Profile
- The user is a developer working on a Python chatbot project.

### Active Goals
- Building a multi-turn conversation agent with memory compaction.

### Key Decisions
- Using async background tasks for memory extraction.

### Important Context
- The project uses OpenAI-compatible API via OpenAIProvider.

### Open Questions
- (none)
"""

FAKE_MEMORY_SUMMARY_V2 = """\
### User Profile
- The user is a developer working on a Python chatbot project named "mybot".

### Active Goals
- Building a multi-turn conversation agent with memory compaction.
- Adding unit tests for memory compaction.

### Key Decisions
- Using async background tasks for memory extraction.
- Extraction triggers every 3 user turns.

### Important Context
- The project uses OpenAI-compatible API via OpenAIProvider.
- Test suite uses pytest with asyncio.

### Open Questions
- (none)
"""


def _make_history(num_user_turns: int) -> list[dict[str, Any]]:
    """Build a synthetic conversation history with *num_user_turns* rounds."""
    history: list[dict[str, Any]] = []
    for i in range(1, num_user_turns + 1):
        history.append({"role": "user", "content": f"User message {i}"})
        history.append({"role": "assistant", "content": f"Assistant reply {i}"})
    return history


def _make_provider() -> OpenAIProvider:
    """Create an OpenAIProvider with a dummy key (we mock all calls)."""
    return OpenAIProvider(api_key="sk-test", default_model="test-model")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestSessionMemoryCompact:
    """Unit tests for SessionMemoryCompact lifecycle."""

    # -- maybe_extract trigger conditions ----------------------------------

    def test_no_extraction_below_min_turns(self):
        """Extraction should NOT start when history has fewer than min_turns user messages."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )
        # 1 user turn — should not trigger
        assert smc.maybe_extract(_make_history(1)) is False
        # 2 user turns — still not enough
        assert smc.maybe_extract(_make_history(2)) is False

    @async_test
    async def test_extraction_triggers_at_min_turns(self):
        """Extraction should trigger once user turns reach min_turns."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )

        with patch.object(
            smc._agent, "run", new_callable=AsyncMock, return_value=FAKE_MEMORY_SUMMARY,
        ):
            history = _make_history(3)
            started = smc.maybe_extract(history)
            assert started is True

            # Wait for the background task to finish
            assert smc._task is not None
            await smc._task

    @async_test
    async def test_no_duplicate_extraction_while_running(self):
        """A second maybe_extract call should NOT start a new task while one is running."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )

        # Use an event to control when the mock finishes
        gate = asyncio.Event()

        async def _slow_run(msg: str) -> str:
            await gate.wait()
            return FAKE_MEMORY_SUMMARY

        with patch.object(smc._agent, "run", side_effect=_slow_run):
            history = _make_history(3)
            first = smc.maybe_extract(history)
            assert first is True

            # Second call while the first is still running
            second = smc.maybe_extract(history)
            assert second is False

            # Release the gate and let the task complete
            gate.set()
            await smc._task

    @async_test
    async def test_extraction_interval(self):
        """After initial extraction, the next should only trigger after extract_interval new turns."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )

        with patch.object(
            smc._agent, "run", new_callable=AsyncMock, return_value=FAKE_MEMORY_SUMMARY,
        ):
            # Turn 3: triggers first extraction
            assert smc.maybe_extract(_make_history(3)) is True
            await smc._task

            # Turn 4: too soon
            assert smc.maybe_extract(_make_history(4)) is False
            # Turn 5: still too soon
            assert smc.maybe_extract(_make_history(5)) is False
            # Turn 6: exactly 3 new turns since last extraction → trigger
            assert smc.maybe_extract(_make_history(6)) is True
            await smc._task

    # -- Memory collection -------------------------------------------------

    @async_test
    async def test_memory_collected_after_task_done(self):
        """get_memory_block should return the extracted memory once the task finishes."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )

        with patch.object(
            smc._agent, "run", new_callable=AsyncMock, return_value=FAKE_MEMORY_SUMMARY,
        ):
            smc.maybe_extract(_make_history(3))
            await smc._task

        memory, collected = smc.get_memory_block()
        assert collected is True
        assert "User Profile" in memory
        assert "developer" in memory

        # Second call should return the same memory but collected=False
        memory2, collected2 = smc.get_memory_block()
        assert collected2 is False
        assert memory2 == memory

    @async_test
    async def test_memory_empty_before_extraction(self):
        """Before any extraction, get_memory_block should return empty string."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )
        memory, collected = smc.get_memory_block()
        assert memory == ""
        assert collected is False

    # -- Multi-turn lifecycle (end-to-end) ---------------------------------

    @async_test
    async def test_multi_turn_lifecycle(self):
        """Simulate a full multi-turn conversation with two rounds of extraction."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )

        call_count = 0

        async def _mock_run(msg: str) -> str:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return FAKE_MEMORY_SUMMARY
            return FAKE_MEMORY_SUMMARY_V2

        with patch.object(smc._agent, "run", side_effect=_mock_run):
            history: list[dict[str, Any]] = []

            # --- Turns 1–2: no extraction ---
            for i in range(1, 3):
                history.append({"role": "user", "content": f"Turn {i}"})
                history.append({"role": "assistant", "content": f"Reply {i}"})
                assert smc.maybe_extract(history) is False

            mem, _ = smc.get_memory_block()
            assert mem == "", "No memory should exist before min_turns"

            # --- Turn 3: first extraction triggers ---
            history.append({"role": "user", "content": "Turn 3"})
            history.append({"role": "assistant", "content": "Reply 3"})
            assert smc.maybe_extract(history) is True
            await smc._task

            mem, collected = smc.get_memory_block()
            assert collected is True
            assert "developer" in mem
            assert "Open Questions" in mem

            # --- Turns 4–5: no extraction ---
            for i in range(4, 6):
                history.append({"role": "user", "content": f"Turn {i}"})
                history.append({"role": "assistant", "content": f"Reply {i}"})
                assert smc.maybe_extract(history) is False

            # --- Turn 6: second extraction triggers ---
            history.append({"role": "user", "content": "Turn 6"})
            history.append({"role": "assistant", "content": "Reply 6"})
            assert smc.maybe_extract(history) is True
            await smc._task

            mem, collected = smc.get_memory_block()
            assert collected is True
            assert "unit tests" in mem  # from V2 summary
            assert call_count == 2

    @async_test
    async def test_existing_memory_passed_to_extractor(self):
        """When memory already exists, it should be included in the extraction prompt."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )

        captured_prompts: list[str] = []

        async def _capture_run(msg: str) -> str:
            captured_prompts.append(msg)
            return FAKE_MEMORY_SUMMARY

        with patch.object(smc._agent, "run", side_effect=_capture_run):
            # First extraction: no existing memory
            smc.maybe_extract(_make_history(3))
            await smc._task
            smc.get_memory_block()  # collect result

            assert len(captured_prompts) == 1
            assert "<existing_memory>" not in captured_prompts[0]

            # Second extraction: should include existing memory
            smc.maybe_extract(_make_history(6))
            await smc._task

            assert len(captured_prompts) == 2
            assert "<existing_memory>" in captured_prompts[1]
            assert "User Profile" in captured_prompts[1]

    # -- Error handling ----------------------------------------------------

    @async_test
    async def test_extraction_failure_keeps_old_memory(self):
        """If extraction fails, the previous memory should be preserved."""
        provider = _make_provider()
        smc = SessionMemoryCompact(
            provider, Path("."), min_turns=3, extract_interval=3,
        )

        call_count = 0

        async def _flaky_run(msg: str) -> str:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return FAKE_MEMORY_SUMMARY
            raise RuntimeError("LLM API error")

        with patch.object(smc._agent, "run", side_effect=_flaky_run):
            # First extraction: succeeds
            smc.maybe_extract(_make_history(3))
            await smc._task
            mem, _ = smc.get_memory_block()
            assert "developer" in mem

            # Second extraction: fails
            smc.maybe_extract(_make_history(6))
            await smc._task

            # Memory should still be the old one (returned by _run_extraction on error)
            mem2, collected = smc.get_memory_block()
            assert collected is True  # task finished, result was collected
            assert mem2 == FAKE_MEMORY_SUMMARY  # old memory preserved

    # -- _format_history ---------------------------------------------------

    def test_format_history_basic(self):
        """_format_history should produce the expected text format."""
        history = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there!"},
            {"role": "user", "content": "Read a file"},
            {"role": "assistant", "content": None, "tool_calls": [...]},
            {"role": "tool", "name": "read_file", "content": "file contents"},
        ]
        result = SessionMemoryCompact._format_history(history)
        assert "[user] Hello" in result
        assert "[assistant] Hi there!" in result
        assert "[tool:read_file] file contents" in result
        # Assistant message with None content should be skipped
        lines = result.strip().split("\n")
        assert len(lines) == 4

    def test_format_history_truncates_long_tool_output(self):
        """Tool outputs longer than 500 chars should be truncated."""
        history = [
            {"role": "tool", "name": "exec", "content": "x" * 1000},
        ]
        result = SessionMemoryCompact._format_history(history)
        assert "…(truncated)" in result
        assert len(result) < 600
