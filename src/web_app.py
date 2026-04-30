"""FastAPI Backend for the Web Dashboard."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.engine import SprintEngine
from src.models import AppConfig

app = FastAPI(title="Sprint Automator Web")

CONFIG_PATH = Path("config.json")
STATIC_DIR = Path(__file__).parent / "static"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# ──────────────────────────────────────────────
#  Global State
# ──────────────────────────────────────────────

class State:
    engine: SprintEngine | None = None
    engine_task: asyncio.Task | None = None
    ws_clients: list[WebSocket] = []

state = State()

# ──────────────────────────────────────────────
#  WebSocket Manager
# ──────────────────────────────────────────────

async def broadcast_ws(message: dict[str, Any]) -> None:
    """Broadcast JSON message to all connected clients."""
    disconnected = []
    for ws in state.ws_clients:
        try:
            await ws.send_json(message)
        except Exception:
            disconnected.append(ws)
    for ws in disconnected:
        state.ws_clients.remove(ws)


def engine_log_callback(msg: str) -> None:
    """Callback from SprintEngine for logs."""
    asyncio.create_task(broadcast_ws({"type": "log", "data": msg}))


def engine_event_callback(event: str, data: dict[str, Any]) -> None:
    """Callback from SprintEngine for state events."""
    asyncio.create_task(broadcast_ws({"type": event, "data": data}))


async def _log_sprint_result(result: Any) -> None:
    """Log the results of a sprint to the UI."""
    for iid, ms in result.per_instance.items():
        status = "OK" if iid not in result.errors else "ERR"
        await broadcast_ws({"type": "log", "data": f"  [{status}] {iid}: {ms:.0f} ms"})

    for iid, err in result.errors.items():
        await broadcast_ws({"type": "log", "data": f"  [ERR] {iid}: {err}"})

    await broadcast_ws({"type": "log", "data": f"  Broadcasted to {len(result.per_instance)} instance(s) in {result.total_ms:.0f} ms"})

# ──────────────────────────────────────────────
#  Routes
# ──────────────────────────────────────────────

@app.get("/")
async def root() -> HTMLResponse:
    """Serve the main HTML page."""
    index_file = STATIC_DIR / "index.html"
    return HTMLResponse(content=index_file.read_text(encoding="utf-8"))


@app.get("/api/config")
async def get_config() -> dict[str, Any]:
    """Return the current configuration."""
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


@app.post("/api/config")
async def save_config(config_data: dict[str, Any]) -> dict[str, str]:
    """Save the updated configuration."""
    # Validate and normalize
    cfg = AppConfig.model_validate(config_data)
    CONFIG_PATH.write_text(json.dumps(cfg.model_dump(by_alias=True), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"status": "ok"}

class ProxyCheckParams(BaseModel):
    proxy_ids: list[str]

@app.post("/api/proxies/check")
async def check_proxies(params: ProxyCheckParams) -> dict[str, Any]:
    import httpx
    cfg = AppConfig.from_file(CONFIG_PATH)
    proxies_to_check = [p for p in cfg.proxies if p.id in params.proxy_ids]
    
    async def _check(proxy: Any):
        auth_str = f"{proxy.username}:{proxy.password}@" if proxy.username and proxy.password else ""
        proxy_url = proxy.server.replace("http://", f"http://{auth_str}") if proxy.server.startswith("http://") else proxy.server
        
        start = time.time()
        try:
            # We use a 10s timeout. If httpx doesn't support the proxy, it throws an error.
            async with httpx.AsyncClient(proxy=proxy_url, timeout=10.0) as client:
                resp = await client.get("http://ip-api.com/json")
                data = resp.json()
                latency = int((time.time() - start) * 1000)
                if data.get("status") == "success":
                    proxy.status = "Working"
                    proxy.country = data.get("countryCode") or data.get("country")
                    proxy.city = data.get("city")
                else:
                    proxy.status = "Working (Unknown Geo)"
                    proxy.country = None
                    proxy.city = None
                proxy.latency_ms = latency
        except Exception:
            proxy.status = "Offline"
            proxy.country = None
            proxy.city = None
            proxy.latency_ms = None
        proxy.last_checked = "Just now"

    if proxies_to_check:
        await asyncio.gather(*[_check(p) for p in proxies_to_check])
        CONFIG_PATH.write_text(json.dumps(cfg.model_dump(by_alias=True), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        
    return {"status": "ok"}


class LaunchParams(BaseModel):
    mock: bool = False

@app.post("/api/launch")
async def launch_engine(params: LaunchParams) -> dict[str, str]:
    if state.engine is not None:
        return {"status": "already_running"}
        
    cfg = AppConfig.from_file(CONFIG_PATH)
    state.engine = SprintEngine(cfg, mock=params.mock)
    state.engine.log_callback = engine_log_callback
    state.engine.event_callback = engine_event_callback

    async def _run_lifecycle():
        try:
            await state.engine.start()
            await state.engine.launch_instances()
            await state.engine.pre_authenticate()
            if not cfg.settings.headless:
                await state.engine.tile_windows()
            
            auth_count = sum(1 for i in state.engine._instances if i.authenticated)
            await broadcast_ws({"type": "status", "data": {"state": "ready", "auth_count": auth_count}})

            if cfg.target_url:
                await broadcast_ws({"type": "log", "data": f"\n[AUTO] Starting automatic sprint to: {cfg.target_url}"})
                res = await state.engine.sprint(cfg.target_url)
                await _log_sprint_result(res)

        except Exception as e:
            await broadcast_ws({"type": "log", "data": f"[ERROR] {e}"})
            await broadcast_ws({"type": "status", "data": {"state": "error"}})

    state.engine_task = asyncio.create_task(_run_lifecycle())
    return {"status": "launched"}


@app.post("/api/shutdown")
async def shutdown_engine() -> dict[str, str]:
    if state.engine is None:
        return {"status": "not_running"}
        
    await state.engine.shutdown()
    state.engine = None
    if state.engine_task:
        state.engine_task.cancel()
        state.engine_task = None
        
    await broadcast_ws({"type": "status", "data": {"state": "idle"}})
    return {"status": "shutdown"}


class SprintParams(BaseModel):
    url: str

@app.post("/api/sprint")
async def execute_sprint(params: SprintParams) -> dict[str, Any]:
    if state.engine is None:
        return {"error": "engine_not_running"}
        
    await broadcast_ws({"type": "status", "data": {"state": "sprinting", "url": params.url}})
    await broadcast_ws({"type": "log", "data": f"\n--- SPRINT: {params.url} ---"})
    
    result = await state.engine.sprint(params.url)
    
    # Send results via logs
    await _log_sprint_result(result)
    
    auth_count = sum(1 for i in state.engine._instances if i.authenticated)
    await broadcast_ws({"type": "status", "data": {"state": "ready", "auth_count": auth_count}})
    
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    state.ws_clients.append(websocket)
    
    # Sync current engine state
    if state.engine is None:
        await websocket.send_json({"type": "status", "data": {"state": "idle"}})
    else:
        auth_count = sum(1 for i in state.engine._instances if getattr(i, "authenticated", False))
        await websocket.send_json({"type": "status", "data": {"state": "ready", "auth_count": auth_count}})

    try:
        while True:
            # We don't really expect incoming messages, but we keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in state.ws_clients:
            state.ws_clients.remove(websocket)
