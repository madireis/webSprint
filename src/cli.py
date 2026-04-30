"""CLI entry-point — the user-facing control loop."""

from __future__ import annotations

import asyncio
import sys

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from src.engine import SprintEngine
from src.models import AppConfig

console = Console()


def _banner() -> None:
    title = Text("Sprint Automator", style="bold white on blue")
    console.print(Panel(title, subtitle="Parallel Browser Automation Controller", expand=False))


async def _run(config_path: str = "config.json", *, mock: bool = False) -> None:
    cfg = AppConfig.from_file(config_path)
    console.print(f"[dim]Loaded {len(cfg.instances)} profile(s) from {config_path}[/dim]")

    if mock:
        console.print("[bold yellow]🧪 MOCK MODE — login will be skipped[/bold yellow]\n")

    engine = SprintEngine(cfg, mock=mock)

    try:
        # 1. Launch browser + instances
        await engine.start()
        await engine.launch_instances()

        # 2. Pre-authenticate (staggered or mock)
        console.print("\n[bold yellow][AUTH][/] Starting pre-authentication…")
        await engine.pre_authenticate()

        # 3. Tile windows
        if not cfg.settings.headless:
            await engine.tile_windows()

        # 4. Ready — count authenticated
        auth_count = sum(1 for i in engine._instances if i.authenticated)
        console.print(
            f"\n[bold green][READY][/] "
            f"All {auth_count} instance(s) logged in. Awaiting Link.\n"
        )

        # 5. Input loop
        while True:
            try:
                url = await asyncio.to_thread(
                    input, "[Sprint] Paste URL (or 'quit'): "
                )
            except (EOFError, KeyboardInterrupt):
                break

            url = url.strip()
            if not url or url.lower() in {"quit", "exit", "q"}:
                break

            if not url.startswith(("http://", "https://")):
                console.print("[red]Invalid URL — must start with http(s)://[/red]")
                continue

            result = await engine.sprint(url)

            # Per-instance breakdown
            for iid, ms in result.per_instance.items():
                status = "[OK]" if iid not in result.errors else "[ERR]"
                console.print(f"  {status} {iid}: {ms:.0f} ms")

            # Errors
            for iid, err in result.errors.items():
                console.print(f"  [red]{iid} error: {err}[/red]")

            console.print(
                f"\n[bold magenta][SPRINT][/] "
                f"Broadcasted to {len(result.per_instance)} instance(s) "
                f"in [bold]{result.total_ms:.0f}[/bold] ms\n"
            )

    finally:
        await engine.shutdown()


def main() -> None:
    """Sync entry-point for the CLI."""
    _banner()

    args = sys.argv[1:]

    # ── Web Dashboard mode ──
    if "--web" in args or "--gui" in args:
        import uvicorn
        import webbrowser
        import threading
        
        # Start browser after a small delay
        threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:8000")).start()
        
        console.print("[bold green]Starting Web Dashboard at http://127.0.0.1:8000[/bold green]")
        uvicorn.run("src.web_app:app", host="127.0.0.1", port=8000, log_level="info")
        return

    # ── Profile management sub-commands ──
    if "--profiles" in args or "--list" in args:
        from src.profiles import list_profiles
        list_profiles()
        return

    if "--add" in args:
        from src.profiles import add_profile
        add_profile()
        return

    if "--delete" in args or "--remove" in args:
        from src.profiles import delete_profile
        delete_profile()
        return

    if "--help" in args or "-h" in args:
        console.print(
            "\n[bold]Usage:[/bold] python -m src [OPTIONS]\n\n"
            "  [cyan]--gui[/cyan]        Launch graphical interface\n"
            "  [cyan]--mock[/cyan]       Skip login (test sprint broadcast)\n"
            "  [cyan]--profiles[/cyan]   List all profiles\n"
            "  [cyan]--add[/cyan]        Add a new profile interactively\n"
            "  [cyan]--delete[/cyan]     Delete a profile interactively\n"
            "  [cyan]--help[/cyan]       Show this help\n"
        )
        return

    # ── Sprint mode ──
    mock = "--mock" in args
    config_path = "config.json"
    for arg in args:
        if arg not in {"--mock"} and not arg.startswith("-"):
            config_path = arg
            break

    asyncio.run(_run(config_path, mock=mock))


if __name__ == "__main__":
    main()

