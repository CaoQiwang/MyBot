"""CLI commands for mybot."""

import asyncio
import sys
import os

# Force UTF-8 encoding for Windows console
if sys.platform == "win32":
    if sys.stdout.encoding != "utf-8":
        os.environ["PYTHONIOENCODING"] = "utf-8"
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

import logging

import typer
from rich.console import Console
from rich.markdown import Markdown

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%H:%M:%S",
)

from mybot import __version__

app = typer.Typer(
    name="mybot",
    help="mybot - Minimal AI Agent",
    no_args_is_help=True,
)

console = Console()


def version_callback(value: bool):
    if value:
        console.print(f"mybot v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        None, "--version", "-v", callback=version_callback, is_eager=True
    ),
):
    """mybot - Minimal AI Agent."""
    pass


@app.command()
def onboard(
    api_key: str = typer.Option("", "--api-key", "-k", help="API key"),
    api_base: str = typer.Option("https://api.openai.com/v1", "--api-base", "-b", help="API base URL"),
    model: str = typer.Option("gpt-4o-mini", "--model", "-m", help="Model name"),
):
    """Initialize mybot configuration."""
    from mybot.config import Config, save_config, get_config_path

    config = Config(api_key=api_key, api_base=api_base, model=model)
    save_config(config)
    path = get_config_path()
    console.print(f"[green]✓[/green] Config saved to {path}")
    if not api_key:
        console.print(f"[yellow]Remember to set your API key in {path}[/yellow]")
    console.print(f"\nTry: [cyan]python -m mybot agent -m \"北京天气怎么样？\"[/cyan]")


@app.command()
def agent(
    message: str = typer.Option(None, "--message", "-m", help="Message to send"),
    config: str = typer.Option(None, "--config", "-c", help="Config file path"),
    markdown: bool = typer.Option(True, "--markdown/--no-markdown", help="Render as Markdown"),
):
    """Interact with the agent."""
    from pathlib import Path
    from mybot.config import load_config, get_config_path
    from mybot.agent.loop import AgentLoop
    from mybot.agent.hook.timing_hook import IterationTimingHook
    from mybot.agent.hook.token_usage_hook import TokenUsageHook
    from mybot.bus.queue import MessageBus
    from mybot.provider import OpenAIProvider

    cfg = load_config(Path(config) if config else None)
    if not cfg.api_key:
        console.print("[red]Error: No API key configured.[/red]")
        console.print("Run: [cyan]python -m mybot onboard --api-key YOUR_KEY[/cyan]")
        console.print(f"Or edit: [cyan]{get_config_path()}[/cyan]")
        raise typer.Exit(1)

    bus = MessageBus()
    provider = OpenAIProvider(
        api_key=cfg.api_key,
        api_base=cfg.api_base,
        default_model=cfg.model,
    )
    timing_hook = IterationTimingHook()
    token_hook = TokenUsageHook()
    agent_loop = AgentLoop(
        bus=bus,
        provider=provider,
        workspace=cfg.workspace_path,
        model=cfg.model,
        max_iterations=cfg.max_iterations,
        max_tokens=cfg.max_tokens,
        temperature=cfg.temperature,
        hooks=[timing_hook, token_hook],
    )

    if message:
        # Single message mode
        async def run_once():
            def _print_progress(text: str):
                console.print(f"  [dim]↳ {text}[/dim]")

            async def _progress(text: str, **kwargs):
                _print_progress(text)

            with console.status("[dim]thinking...[/dim]", spinner="dots"):
                response = await agent_loop.process_direct(message, on_progress=_progress)
            console.print()
            body = Markdown(response) if markdown else response
            console.print(body)
            if timing_hook.durations:
                console.print()
                console.print(f"⏱ time_usage:\n{timing_hook.summary()}")
            if token_hook.records:
                console.print(f"📊 token_usage:\n{token_hook.summary()}")

        asyncio.run(run_once())
    else:
        # Interactive mode
        console.print(f"mybot v{__version__} - Interactive mode (type [bold]exit[/bold] or [bold]Ctrl+C[/bold] to quit)\n")

        async def run_interactive():
            from mybot.bus.events import InboundMessage

            bus_task = asyncio.create_task(agent_loop.run())
            turn_done = asyncio.Event()
            turn_done.set()
            turn_response: list[str] = []

            async def _consume_outbound():
                while True:
                    try:
                        msg = await asyncio.wait_for(bus.consume_outbound(), timeout=1.0)
                        if msg.metadata.get("_progress"):
                            console.print(f"  [dim]↳ {msg.content}[/dim]")
                        elif not turn_done.is_set():
                            if msg.content:
                                turn_response.append(msg.content)
                            turn_done.set()
                        elif msg.content:
                            console.print()
                            body = Markdown(msg.content) if markdown else msg.content
                            console.print(body)
                    except asyncio.TimeoutError:
                        continue
                    except asyncio.CancelledError:
                        break

            outbound_task = asyncio.create_task(_consume_outbound())

            try:
                while True:
                    try:
                        # Use asyncio-friendly input
                        user_input = await asyncio.get_event_loop().run_in_executor(
                            None, lambda: input("You: ")
                        )
                        command = user_input.strip()
                        if not command:
                            continue
                        if command.lower() in {"exit", "quit", "/exit", "/quit"}:
                            console.print("Goodbye!")
                            break

                        turn_done.clear()
                        turn_response.clear()

                        await bus.publish_inbound(InboundMessage(
                            channel="cli", sender_id="user",
                            chat_id="direct", content=user_input,
                        ))

                        with console.status("[dim]thinking...[/dim]", spinner="dots"):
                            await turn_done.wait()

                        if turn_response:
                            console.print()
                            body = Markdown(turn_response[0]) if markdown else turn_response[0]
                            console.print(body)
                            if timing_hook.durations:
                                console.print(f"⏱ time_usage:\n{timing_hook.summary()}")
                                timing_hook.durations.clear()
                            if token_hook.records:
                                console.print(f"📊 token_usage:\n{token_hook.summary()}")
                                token_hook.records.clear()
                            console.print()

                    except (KeyboardInterrupt, EOFError):
                        console.print("\nGoodbye!")
                        break
            finally:
                agent_loop.stop()
                outbound_task.cancel()
                await asyncio.gather(bus_task, outbound_task, return_exceptions=True)

        asyncio.run(run_interactive())
