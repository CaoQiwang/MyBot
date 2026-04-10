"""Agent loop: the core processing engine."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Awaitable, Callable

from mybot.agent.context.context_builder import ContextBuilder
from mybot.agent.context.microCompact import MicroCompact
from mybot.agent.context.sessionMemoryCompact import SessionMemoryCompact
from mybot.agent.skills import BUILTIN_SKILLS_DIR
from mybot.agent.tools.filesystem import EditFileTool, ListDirTool, ReadFileTool, WriteFileTool
from mybot.agent.tools.message import MessageTool
from mybot.agent.tools.registry import ToolRegistry
from mybot.agent.tools.shell import ExecTool
from mybot.agent.tools.arxiv import ArxivTool
from mybot.agent.tools.pdf import PDFReaderTool
from mybot.agent.tools.github import GitHubRepoTool
from mybot.agent.tools.web import WebFetchTool, WebSearchTool
from mybot.agent.hook import AgentHook, AgentHookContext, CompositeHook
from mybot.bus.events import InboundMessage, OutboundMessage
from mybot.bus.queue import MessageBus
from mybot.provider import OpenAIProvider


class AgentLoop:
    """
    The agent loop is the core processing engine.

    1. Receives messages from the bus
    2. Builds context with history
    3. Calls the LLM
    4. Executes tool calls
    5. Sends responses back
    """

    def __init__(
        self,
        bus: MessageBus,
        provider: OpenAIProvider,
        workspace: Path,
        model: str | None = None,
        max_iterations: int = 20,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        hooks: list[AgentHook] | None = None,
    ):
        self.bus = bus
        self.provider = provider
        self.workspace = workspace
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.model = model or provider.default_model
        self.max_iterations = max_iterations
        self.max_tokens = max_tokens
        self.temperature = temperature

        self.hook: AgentHook = CompositeHook(hooks) if hooks else AgentHook()
        self.context = ContextBuilder(workspace)
        self.compactor = MicroCompact(recent_rounds=2)
        self.session_memory = SessionMemoryCompact(provider, workspace, model=model)
        self.tools = ToolRegistry()
        self._running = False
        self._history: list[dict[str, Any]] = []
        self.message_tool = MessageTool(
            send_callback=self.bus.publish_outbound,
        )

        self._register_default_tools()

    def _register_default_tools(self) -> None:
        """Register the default set of tools."""
        self.tools.register(
            ReadFileTool(
                workspace=self.workspace,
                allowed_dir=None,
                extra_allowed_dirs=[BUILTIN_SKILLS_DIR],
            )
        )
        self.tools.register(
            WriteFileTool(
                workspace=self.workspace,
                allowed_dir=None,
                extra_allowed_dirs=[BUILTIN_SKILLS_DIR],
            )
        )
        self.tools.register(
            EditFileTool(
                workspace=self.workspace,
                allowed_dir=None,
                extra_allowed_dirs=[BUILTIN_SKILLS_DIR],
            )
        )
        self.tools.register(
            ListDirTool(
                workspace=self.workspace,
                allowed_dir=None,
                extra_allowed_dirs=[BUILTIN_SKILLS_DIR],
            )
        )
        self.tools.register(
            ExecTool(
                working_dir=str(self.workspace),
                timeout=60,
                restrict_to_workspace=False,
            )
        )
        self.tools.register(WebSearchTool())
        self.tools.register(WebFetchTool())
        self.tools.register(ArxivTool())
        self.tools.register(PDFReaderTool(workspace=str(self.workspace)))
        self.tools.register(GitHubRepoTool())
        self.tools.register(self.message_tool)

    async def _run_agent_loop(
        self,
        initial_messages: list[dict],
        on_progress: Callable[..., Awaitable[None]] | None = None,
    ) -> tuple[str | None, list[dict]]:
        """Run the agent iteration loop."""
        messages = initial_messages
        iteration = 0
        final_content = None

        while iteration < self.max_iterations:
            iteration += 1

            hook_ctx = AgentHookContext(iteration=iteration, messages=messages)
            await self.hook.before_iteration(hook_ctx)

            tool_defs = self.tools.get_definitions()
            response = await self.provider.chat(
                messages=messages,
                tools=tool_defs,
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )

            hook_ctx.response = response
            hook_ctx.usage = response.usage

            if response.finish_reason == "error":
                hook_ctx.error = response.content or "Sorry, I encountered an error."
                final_content = hook_ctx.error
                await self.hook.after_iteration(hook_ctx)
                break

            if response.has_tool_calls:
                if on_progress and response.content:
                    await on_progress(response.content)

                hook_ctx.tool_calls = response.tool_calls
                await self.hook.before_execute_tools(hook_ctx)

                tool_call_dicts = [tc.to_openai_tool_call() for tc in response.tool_calls]
                messages = self.context.add_assistant_message(
                    messages, response.content, tool_call_dicts,
                )

                for tool_call in response.tool_calls:
                    args_str = json.dumps(tool_call.arguments, ensure_ascii=False)
                    if on_progress:
                        await on_progress(f'{tool_call.name}({args_str})')
                    result = await self.tools.execute(tool_call.name, tool_call.arguments)
                    hook_ctx.tool_results.append(result)
                    messages = self.context.add_tool_result(
                        messages, tool_call.id, tool_call.name, result,
                    )
            else:
                messages = self.context.add_assistant_message(messages, response.content)
                final_content = response.content
                hook_ctx.final_content = final_content
                await self.hook.after_iteration(hook_ctx)
                break

            await self.hook.after_iteration(hook_ctx)

            if hook_ctx.stop_reason:
                final_content = hook_ctx.final_content or hook_ctx.stop_reason
                break

        if final_content is None and iteration >= self.max_iterations:
            final_content = f"Reached max iterations ({self.max_iterations}) without completing."

        final_content = self.hook.finalize_content(
            AgentHookContext(iteration=iteration, messages=messages),
            final_content,
        )

        return final_content, messages

    async def run(self) -> None:
        """Run the agent loop, consuming messages from the bus."""
        self._running = True

        while self._running:
            try:
                msg = await asyncio.wait_for(self.bus.consume_inbound(), timeout=1.0)
            except asyncio.TimeoutError:
                continue

            try:
                response = await self._process_message(msg)
                if response:
                    await self.bus.publish_outbound(response)
            except Exception as e:
                await self.bus.publish_outbound(OutboundMessage(
                    channel=msg.channel, chat_id=msg.chat_id,
                    content=f"Sorry, I encountered an error: {e}",
                ))

    async def _process_message(
        self,
        msg: InboundMessage,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> OutboundMessage | None:
        """Process a single inbound message and return the response."""
        self.message_tool.set_context(
            channel=msg.channel,
            chat_id=msg.chat_id,
            message_id=msg.metadata.get("message_id"),
        )
        self.message_tool.start_turn()

        compacted_history, cleared_count = self.compactor.compact(self._history)
        memory_block, memory_collected = self.session_memory.get_memory_block()
        if memory_collected:
            await self.hook.on_memory_extract(started=False, memory=memory_block)
        initial_messages = self.context.build_messages(
            history=compacted_history,
            current_message=msg.content,
            session_memory=memory_block,
        )

        async def _bus_progress(content: str, **kwargs) -> None:
            meta = {"_progress": True}
            await self.bus.publish_outbound(OutboundMessage(
                channel=msg.channel, chat_id=msg.chat_id, content=content, metadata=meta,
            ))

        final_content, all_msgs = await self._run_agent_loop(
            initial_messages, on_progress=on_progress or _bus_progress,
        )

        # Save new turn to in-memory history (skip system prompt)
        for m in all_msgs[1 + len(self._history):]:
            self._history.append(m)

        # Trigger async memory extraction (non-blocking)
        extraction_started = self.session_memory.maybe_extract(self._history)
        if extraction_started:
            await self.hook.on_memory_extract(started=True)

        return OutboundMessage(
            channel=msg.channel, chat_id=msg.chat_id,
            content=final_content or "Done.",
        )

    def stop(self) -> None:
        self._running = False

    async def process_direct(
        self,
        content: str,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> str:
        """Process a message directly (for CLI single-message mode)."""
        msg = InboundMessage(channel="cli", sender_id="user", chat_id="direct", content=content)
        response = await self._process_message(msg, on_progress=on_progress)
        return response.content if response else ""
