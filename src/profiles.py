"""Interactive profile manager — add, delete, and list profiles in config.json."""

from __future__ import annotations

import json
import random
from pathlib import Path

from rich.console import Console
from rich.table import Table

from src.models import AppConfig

console = Console()

CONFIG_PATH = Path("config.json")

# ── User-Agent pool for randomisation ───────

_USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) "
        "Gecko/20100101 Firefox/133.0"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
]

_VIEWPORTS = [
    (1280, 720),
    (1366, 768),
    (1440, 900),
    (1536, 864),
    (1920, 1080),
]


def _load_raw(path: Path = CONFIG_PATH) -> dict:
    """Load config.json as a raw dict."""
    return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _save_raw(data: dict, path: Path = CONFIG_PATH) -> None:
    """Write data back to config.json with pretty formatting."""
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ── List ─────────────────────────────────────

def list_profiles(path: Path = CONFIG_PATH) -> None:
    """Display all profiles in a Rich table."""
    cfg = AppConfig.from_file(path)
    table = Table(title="Browser Profiles", show_lines=True)
    table.add_column("#", style="dim", width=3)
    table.add_column("ID", style="bold cyan")
    table.add_column("Username")
    table.add_column("User-Agent", max_width=50, no_wrap=True)
    table.add_column("Proxy")
    table.add_column("Viewport")

    for idx, inst in enumerate(cfg.instances, 1):
        proxy_str = inst.proxy.server if inst.proxy else "[dim]none[/dim]"
        ua_short = inst.user_agent[:47] + "..." if len(inst.user_agent) > 50 else inst.user_agent
        table.add_row(
            str(idx),
            inst.id,
            inst.credentials.user,
            ua_short,
            proxy_str,
            f"{inst.viewport.width}x{inst.viewport.height}",
        )

    console.print(table)
    console.print(f"[dim]Total: {len(cfg.instances)} profile(s)[/dim]\n")


# ── Add ──────────────────────────────────────

def add_profile(path: Path = CONFIG_PATH) -> None:
    """Interactively add a new profile to config.json."""
    data = _load_raw(path)

    existing_ids = {inst["id"] for inst in data.get("instances", [])}
    next_num = len(existing_ids) + 1

    console.print("\n[bold cyan]+ Add New Profile[/bold cyan]\n")

    # ID
    default_id = f"Profile_{next_num:02d}"
    profile_id = input(f"  Profile ID [{default_id}]: ").strip() or default_id
    if profile_id in existing_ids:
        console.print(f"[red]  Error: ID '{profile_id}' already exists.[/red]")
        return

    # Credentials
    username = input("  Username: ").strip()
    if not username:
        console.print("[red]  Error: Username cannot be empty.[/red]")
        return
    password = input("  Password: ").strip()
    if not password:
        console.print("[red]  Error: Password cannot be empty.[/red]")
        return

    # Proxy (optional)
    proxy_input = input("  Proxy server (blank for none): ").strip()
    proxy = None
    if proxy_input:
        proxy_user = input("  Proxy username (blank for none): ").strip() or None
        proxy_pass = input("  Proxy password (blank for none): ").strip() or None
        proxy = {"server": proxy_input, "username": proxy_user, "password": proxy_pass}

    # Auto-assign unique UA and viewport
    ua = random.choice(_USER_AGENTS)
    vw, vh = random.choice(_VIEWPORTS)
    # Add slight jitter to viewport to make it unique
    vw += random.randint(-2, 2)
    vh += random.randint(-2, 2)

    new_instance = {
        "id": profile_id,
        "credentials": {"user": username, "pass": password},
        "user_agent": ua,
        "proxy": proxy,
        "viewport": {"width": vw, "height": vh},
    }

    data.setdefault("instances", []).append(new_instance)
    _save_raw(data, path)

    console.print(f"\n[bold green]✅ Added '{profile_id}' ({username})[/bold green]")
    console.print(f"[dim]   UA: {ua[:60]}...[/dim]")
    console.print(f"[dim]   Viewport: {vw}x{vh}[/dim]\n")


# ── Delete ───────────────────────────────────

def delete_profile(path: Path = CONFIG_PATH) -> None:
    """Interactively delete a profile from config.json."""
    data = _load_raw(path)
    instances = data.get("instances", [])

    if not instances:
        console.print("[yellow]No profiles to delete.[/yellow]")
        return

    console.print("\n[bold red]🗑  Delete Profile[/bold red]\n")

    # Show numbered list
    for idx, inst in enumerate(instances, 1):
        console.print(f"  {idx}. {inst['id']} ({inst['credentials']['user']})")

    console.print()
    choice = input("  Enter number to delete (or 'cancel'): ").strip()

    if choice.lower() in {"cancel", "c", ""}:
        console.print("[dim]  Cancelled.[/dim]\n")
        return

    try:
        index = int(choice) - 1
        if index < 0 or index >= len(instances):
            raise ValueError
    except ValueError:
        console.print("[red]  Invalid selection.[/red]\n")
        return

    removed = instances.pop(index)
    _save_raw(data, path)

    console.print(
        f"\n[bold green]✅ Deleted '{removed['id']}' "
        f"({removed['credentials']['user']})[/bold green]\n"
    )
