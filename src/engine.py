"""Core async orchestrator — launches, authenticates, and sprints browser instances."""

from __future__ import annotations

import asyncio
import ctypes
import time
from dataclasses import dataclass, field

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright
from rich.console import Console

from src.models import AppConfig, InstanceConfig

console = Console()

# ──────────────────────────────────────────────
#  Window tiling (Win32)
# ──────────────────────────────────────────────

def _get_screen_size() -> tuple[int, int]:
    """Return (width, height) of the primary monitor via Win32 API."""
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))


# ──────────────────────────────────────────────
#  Data containers
# ──────────────────────────────────────────────

@dataclass
class ManagedInstance:
    """Runtime state for one browser profile."""

    config: InstanceConfig
    context: BrowserContext | None = None
    page: Page | None = None
    authenticated: bool = False


@dataclass
class SprintResult:
    """Outcome of a sprint broadcast."""

    url: str
    total_ms: float
    per_instance: dict[str, float] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


# ──────────────────────────────────────────────
#  Engine
# ──────────────────────────────────────────────

class SprintEngine:
    """Manages the full lifecycle: launch → authenticate → sprint → shutdown."""

    def __init__(self, config: AppConfig, *, mock: bool = False) -> None:
        self._cfg = config
        self._mock = mock
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._instances: list[ManagedInstance] = []
        self._sem = asyncio.Semaphore(config.settings.concurrency_limit)
        
        # Callbacks for web dashboard integration
        self.log_callback = None
        self.event_callback = None

    def _log(self, msg: str) -> None:
        console.print(msg)
        if self.log_callback:
            # Strip rich markup simply by removing brackets for web (a proper strip could be used, but this works for basic tags)
            import re
            plain = re.sub(r"\[.*?\]", "", msg)
            self.log_callback(plain)
            
    def _emit(self, event: str, data: dict) -> None:
        if self.event_callback:
            self.event_callback(event, data)

    # ── lifecycle ──────────────────────────────

    async def start(self) -> None:
        """Launch Playwright and the shared Chromium browser."""
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=self._cfg.settings.headless,
            slow_mo=self._cfg.settings.slow_mo,
        )
        self._log("[bold cyan][ENGINE][/] Chromium launched.")
        self._emit("status", {"state": "launching"})

    async def shutdown(self) -> None:
        """Gracefully close all contexts and the browser."""
        for inst in self._instances:
            if inst.context:
                await inst.context.close()
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()
        self._log("[bold cyan][ENGINE][/] Shutdown complete.")
        self._emit("status", {"state": "idle"})

    # ── instance creation ─────────────────────

    async def launch_instances(self) -> None:
        """Create an isolated BrowserContext + Page for every profile."""
        tasks = [self._create_instance(ic) for ic in self._cfg.instances]
        self._instances = await asyncio.gather(*tasks)
        self._log(
            f"[bold cyan][ENGINE][/] {len(self._instances)} instance(s) created."
        )

    async def _create_instance(self, ic: InstanceConfig) -> ManagedInstance:
        """Spin up one isolated context with unique fingerprint."""
        assert self._browser is not None

        ctx_kwargs: dict[str, object] = {
            "user_agent": ic.user_agent,
            "viewport": {"width": ic.viewport.width, "height": ic.viewport.height},
            "ignore_https_errors": True,
        }
        if ic.proxy_id:
            proxy_cfg = next((p for p in self._cfg.proxies if p.id == ic.proxy_id), None)
            if proxy_cfg:
                ctx_kwargs["proxy"] = {
                    "server": proxy_cfg.server,
                    **({"username": proxy_cfg.username} if proxy_cfg.username else {}),
                    **({"password": proxy_cfg.password} if proxy_cfg.password else {}),
                }

        ctx = await self._browser.new_context(**ctx_kwargs)  # type: ignore[arg-type]
        ctx.set_default_timeout(self._cfg.settings.default_timeout_ms)
        page = await ctx.new_page()
        return ManagedInstance(config=ic, context=ctx, page=page)

    # ── authentication ────────────────────────

    async def pre_authenticate(self) -> None:
        """Log every instance into the target platform with staggered delays."""
        if self._mock:
            await self._mock_authenticate()
            return
        for idx, inst in enumerate(self._instances):
            if idx > 0:
                await asyncio.sleep(self._cfg.stagger_delay_s)
            await self._login_instance(inst)

    async def _mock_authenticate(self) -> None:
        """Mock mode: skip login, park on about:blank, mark all as ready."""
        for inst in self._instances:
            assert inst.page is not None
            await inst.page.goto("about:blank")
            inst.authenticated = True
            self._log(
                f"[bold green][AUTH][/] {inst.config.id}: [OK] Mock — skipped login"
            )

    async def _login_instance(self, inst: ManagedInstance) -> None:
        """Perform the login sequence for a single instance."""
        assert inst.page is not None
        iid = inst.config.id
        sel = self._cfg.login_selectors

        try:
            await inst.page.goto(self._cfg.login_url, wait_until="domcontentloaded")
            await inst.page.fill(sel.username_field, inst.config.credentials.user)
            await inst.page.fill(sel.password_field, inst.config.credentials.pass_)
            await inst.page.click(sel.submit_button)
            await inst.page.wait_for_load_state("networkidle")
            inst.authenticated = True
            self._log(f"[bold green][AUTH][/] {iid}: [OK] Success")
        except Exception as exc:
            self._log(f"[bold red][AUTH][/] {iid}: [ERR] {exc}")

    # ── sprint ────────────────────────────────

    async def sprint(self, url: str) -> SprintResult:
        """Broadcast *url* to every authenticated page in parallel."""
        t0 = time.perf_counter_ns()

        async def _navigate(inst: ManagedInstance) -> tuple[str, float, str | None]:
            assert inst.page is not None
            start = time.perf_counter_ns()
            try:
                async with self._sem:
                    await inst.page.goto(url, wait_until="commit")
                elapsed = (time.perf_counter_ns() - start) / 1_000_000
                return inst.config.id, elapsed, None
            except Exception as exc:
                elapsed = (time.perf_counter_ns() - start) / 1_000_000
                return inst.config.id, elapsed, str(exc)

        results = await asyncio.gather(
            *[_navigate(i) for i in self._instances if i.authenticated]
        )

        total_ms = (time.perf_counter_ns() - t0) / 1_000_000
        sr = SprintResult(url=url, total_ms=total_ms)
        for iid, ms, err in results:
            sr.per_instance[iid] = ms
            if err:
                sr.errors[iid] = err

        return sr

    # ── window tiling ─────────────────────────

    async def tile_windows(self) -> None:
        """Arrange headed browser windows in a non-overlapping grid."""
        n = len(self._instances)
        if n == 0:
            return

        screen_w, screen_h = _get_screen_size()
        cols = int(n**0.5) + (1 if int(n**0.5) ** 2 < n else 0)
        rows = (n + cols - 1) // cols
        tile_w = screen_w // cols
        tile_h = screen_h // rows

        for idx, inst in enumerate(self._instances):
            if inst.page is None:
                continue
            col = idx % cols
            row = idx // cols
            x = col * tile_w
            y = row * tile_h

            cdp = inst.context
            if cdp is None:
                continue

            # Use CDP to set window bounds
            try:
                cdp_session = await inst.page.context.new_cdp_session(inst.page)
                # First, get the current windowId
                result = await cdp_session.send("Browser.getWindowForTarget")
                window_id = result["windowId"]
                await cdp_session.send(
                    "Browser.setWindowBounds",
                    {
                        "windowId": window_id,
                        "bounds": {
                            "left": x,
                            "top": y,
                            "width": tile_w,
                            "height": tile_h,
                            "windowState": "normal",
                        },
                    },
                )
            except Exception:
                # Fallback — just resize the viewport
                await inst.page.set_viewport_size(
                    {"width": tile_w - 16, "height": tile_h - 80}
                )

        self._log(
            f"[bold cyan][TILE][/] {n} window(s) arranged in {cols}x{rows} grid."
        )
