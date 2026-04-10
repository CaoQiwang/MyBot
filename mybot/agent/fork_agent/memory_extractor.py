"""MemoryExtractorAgent — extracts session memory summaries via ForkAgent."""

from __future__ import annotations

from pathlib import Path

from mybot.agent.fork_agent.base import ForkAgent
from mybot.provider import OpenAIProvider

# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a **memory extraction assistant**. Your sole job is to read
a conversation history and produce a concise **session memory summary**
following the template below.

## Rules
- Only include information that is **explicitly present** in the conversation.
- Do NOT fabricate or assume anything.
- Merge with any existing memory block provided; drop items that are
  no longer relevant, update changed items, and append new ones.
- Keep each bullet to ONE sentence.
- Use the SAME language as the conversation.

## Output Template

### User Profile
- (Key facts about the user: name, role, preferences …)

### Active Goals
- (What the user is currently working on or trying to achieve)

### Key Decisions
- (Important decisions or conclusions reached during the session)

### Important Context
- (Technical details, constraints, environment info, etc.)

### Open Questions
- (Unresolved questions or pending items)

Return ONLY the filled-in template — no extra commentary.
"""

# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------


class MemoryExtractorAgent(ForkAgent):
    """Fork agent that distils a conversation into a structured memory block.

    It needs no tools — purely text-in / text-out — so it overrides
    ``allowed_tool_names`` to an empty list.
    """

    @property
    def system_prompt(self) -> str:
        return _SYSTEM_PROMPT

    @property
    def allowed_tool_names(self) -> list[str]:
        return []

    def __init__(
        self,
        provider: OpenAIProvider,
        workspace: Path,
        *,
        model: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ):
        super().__init__(
            provider,
            workspace,
            model=model,
            max_iterations=1,      # single-shot, no tool loop needed
            max_tokens=max_tokens,
            temperature=temperature,
        )
