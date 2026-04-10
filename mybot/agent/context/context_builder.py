"""Context builder for assembling agent prompts."""

import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from mybot.agent.skills import SkillsLoader


class ContextBuilder:
    """Builds the context (system prompt + messages) for the agent."""

    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.skills = SkillsLoader(workspace)

    def build_system_prompt(self, *, session_memory: str = "") -> str:
        """Build the system prompt from identity, skills, memory, etc."""
        parts = [self._get_identity()]

        # Session memory: injected from async background extraction
        if session_memory:
            parts.append(
                "# Session Memory\n\n"
                "The following is a summary of the current conversation so far. "
                "Use it to maintain continuity.\n\n"
                + session_memory
            )

        # Always-on skills: injected directly into the system prompt
        always_skills = self.skills.get_always_skills()
        if always_skills:
            always_content = self.skills.load_skills_for_context(always_skills)
            if always_content:
                parts.append(f"# Active Skills\n\n{always_content}")

        # Skills summary: agent can read full content via read_file when needed
        skills_summary = self.skills.build_skills_summary()
        if skills_summary:
            parts.append(
                "# Skills\n\n"
                "The following skills extend your capabilities. "
                "To use a skill, read its SKILL.md file using the read_file tool.\n\n"
                + skills_summary
            )

        return "\n\n---\n\n".join(parts)

    def _get_identity(self) -> str:
        """Get the core identity section."""
        system = platform.system()
        runtime = f"{'macOS' if system == 'Darwin' else system} {platform.machine()}, Python {platform.python_version()}"
        now = datetime.now().strftime("%Y-%m-%d %H:%M (%A)")
        tz = time.strftime("%Z") or "UTC"

        return f"""# mybot

You are mybot, a helpful AI assistant.

## Runtime
{runtime}
Current Time: {now} ({tz})

## Workspace
{self.workspace}

## Guidelines
- State intent before tool calls, but NEVER predict results before receiving them.
- If a tool call fails, analyze the error before retrying.
- Reply in the same language the user uses."""

    def build_messages(
        self,
        history: list[dict[str, Any]],
        current_message: str,
        *,
        session_memory: str = "",
    ) -> list[dict[str, Any]]:
        """Build the complete message list for an LLM call."""
        return [
            {"role": "system", "content": self.build_system_prompt(session_memory=session_memory)},
            *history,
            {"role": "user", "content": current_message},
        ]

    @staticmethod
    def add_tool_result(
        messages: list[dict[str, Any]],
        tool_call_id: str, tool_name: str, result: str,
    ) -> list[dict[str, Any]]:
        """Add a tool result to the message list."""
        messages.append({
            "role": "tool",
            "tool_call_id": tool_call_id,
            "name": tool_name,
            "content": result,
        })
        return messages

    @staticmethod
    def add_assistant_message(
        messages: list[dict[str, Any]],
        content: str | None,
        tool_calls: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Add an assistant message to the message list."""
        msg: dict[str, Any] = {"role": "assistant", "content": content}
        if tool_calls:
            msg["tool_calls"] = tool_calls
        messages.append(msg)
        return messages
