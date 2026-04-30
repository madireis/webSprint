"""Pydantic V2 configuration models for Sprint Automator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ProxyConfig(BaseModel):
    """Per-instance HTTP/SOCKS5 proxy settings."""
    id: str
    server: str
    username: str | None = None
    password: str | None = None
    status: str | None = None
    last_checked: str | None = None
    country: str | None = None
    city: str | None = None
    latency_ms: int | None = None


class ViewportConfig(BaseModel):
    """Browser viewport dimensions."""

    width: int = 1280
    height: int = 720


class Credentials(BaseModel):
    """Login credentials for a single account."""

    user: str
    pass_: str = Field(alias="pass")

    model_config = {"populate_by_name": True}


class LoginSelectors(BaseModel):
    """CSS selectors for the login form — customise per target platform."""

    username_field: str = "#username"
    password_field: str = "#password"
    submit_button: str = "button[type='submit']"


class InstanceConfig(BaseModel):
    """Configuration for a single browser instance / profile."""

    id: str
    credentials: Credentials
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    proxy_id: str | None = None
    viewport: ViewportConfig = ViewportConfig()


class Settings(BaseModel):
    """Global automation settings."""

    headless: bool = False
    slow_mo: int = 0
    concurrency_limit: int = 5
    default_timeout_ms: int = 5000


class AppConfig(BaseModel):
    """Root configuration loaded from config.json."""

    login_url: str = "https://example.com/login"
    target_url: str | None = None
    login_selectors: LoginSelectors = LoginSelectors()
    stagger_delay_s: float = 1.5
    settings: Settings = Settings()
    proxies: list[ProxyConfig] = Field(default_factory=list)
    instances: list[InstanceConfig]

    @classmethod
    def from_file(cls, path: str | Path = "config.json") -> AppConfig:
        """Load and validate configuration from a JSON file."""
        raw: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.model_validate(raw)
