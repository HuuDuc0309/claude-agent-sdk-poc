"""Cấu hình backend, đọc từ biến môi trường / .env.

Phase 0: chỉ có config + /health. Mọi module khác import `settings` từ đây.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# repo root = .../agent-sdk
REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / "backend" / ".env")


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings:
    """Đọc env một lần lúc import. Đơn giản hơn BaseSettings cho mục đích học."""

    app_name: str = os.getenv("APP_NAME", "Claude Agent SDK POC")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # --- Claude Code ---
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    # Để trống ("" ) = không ép model, CLI dùng ANTHROPIC_MODEL của môi trường.
    model: str | None = os.getenv("AGENT_MODEL") or None
    permission_mode: str = os.getenv("AGENT_PERMISSION_MODE", "default")

    # cwd của subprocess Claude Code. Agent chỉ thấy thư mục này.
    workdir: Path = Path(os.getenv("AGENT_WORKDIR") or (REPO_ROOT / "workspace")).resolve()

    allowed_tools: list[str] = _split_csv(
        os.getenv("AGENT_ALLOWED_TOOLS", "Read,Glob,Grep,WebSearch,WebFetch,TodoWrite")
    )
    permission_timeout: float = float(os.getenv("AGENT_PERMISSION_TIMEOUT", "300"))

    frontend_origin: str = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")


settings = Settings()