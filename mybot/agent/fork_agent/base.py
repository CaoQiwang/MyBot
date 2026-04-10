"""ForkAgent base class — lightweight sub-agents with restricted tools."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from mybot.agent.tools.base import Tool
from mybot.agent.tools.filesystem import EditFileTool, ListDirTool, ReadFileTool, WriteFileTool
from mybot.agent.tools.registry import ToolRegistry
from mybot.provider import OpenAIProvider


# All tool classes that a ForkAgent may use, keyed by their tool name.
_FORK_TOOL_CATALOG: dict[str, type[Tool]] = {
    "read_file": ReadFileTool,
    "write_file": WriteFileTool,
    "edit_file": EditFileTool,
    "list_dir": ListDirTool,
}


class ForkAgent(ABC):
    """
    Base class for *fork agents* — small, focused sub-agents spawned by the
    main AgentLoop to carry out a narrow task (e.g. memory extraction,
    summarisation, code review).

    Key characteristics:
    - **Restricted tools**: only a subset of tools is registered (default:
      read_file / write_file / edit_file).  Subclasses override
      ``allowed_tool_names`` to customise.
    - **Own prompt**: each fork agent defines its own ``system_prompt``.
    - **No bus**: fork agents are purely request/response; they do not
      interact with the message bus.
    """

    # ------------------------------------------------------------------
    # Subclass interface
    # ------------------------------------------------------------------

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Return the system prompt for this fork agent."""
        ...

    @property
    def allowed_tool_names(self) -> list[str]:
        """Tool names this agent is allowed to use.

        Defaults to file read / write / edit.  Override in subclasses to
        expand or restrict further.  Names must match keys in
        ``_FORK_TOOL_CATALOG`` or be tools added via ``register_extra_tool``.
        """
        return ["read_file", "write_file", "edit_file"]

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(
        self,
        provider: OpenAIProvider,
        workspace: Path,
        *,
        model: str | None = None,
        max_iterations: int = 5,
        max_tokens: int = 4096,
        temperature: float = 0.4,
    ):
        self.provider = provider
        self.workspace = workspace
        self.model = model or provider.default_model
        self.max_iterations = max_iterations
        self.max_tokens = max_tokens
        self.temperature = temperature

        self.tools = ToolRegistry()
        self._register_tools()

    # ------------------------------------------------------------------
    # Tool registration
    # ------------------------------------------------------------------

    def _register_tools(self) -> None:
        """Register only the tools listed in ``allowed_tool_names``."""
        for name in self.allowed_tool_names:
            cls = _FORK_TOOL_CATALOG.get(name)
            if cls is None:
                continue
            # Filesystem tools require workspace kwarg
            tool = cls(workspace=self.workspace, allowed_dir=None)
            self.tools.register(tool)

    def register_extra_tool(self, tool: Tool) -> None:
        """Manually register an additional tool (not from the catalog)."""
        self.tools.register(tool)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    async def run(self, user_message: str) -> str:
        """Run the fork agent with a single user message and return the final text."""
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_message},
        ]

        for _ in range(self.max_iterations):
            tool_defs = self.tools.get_definitions() or None
            response = await self.provider.chat(
                messages=messages,
                tools=tool_defs,
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )

            if response.finish_reason == "error":
                return response.content or "Fork agent encountered an error."

            if response.has_tool_calls:
                # Append the assistant message (with tool_calls)
                tool_call_dicts = [tc.to_openai_tool_call() for tc in response.tool_calls]
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.content,
                }
                if tool_call_dicts:
                    assistant_msg["tool_calls"] = tool_call_dicts
                messages.append(assistant_msg)

                # Execute each tool call and append results
                for tc in response.tool_calls:
                    result = await self.tools.execute(tc.name, tc.arguments)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": result,
                    })
            else:
                # No tool calls — final answer
                return response.content or ""

        return f"Fork agent reached max iterations ({self.max_iterations}) without completing."
