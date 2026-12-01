"""Smoke test Phase 1: gọi /api/chat thật qua SDK (cần Claude Code CLI đã login).

Chạy:  python tools\smoke_phase1.py   (dùng venv)"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.schemas import ChatRequest  # noqa: E402
from app.routes.chat import chat  # noqa: E402


async def main() -> None:
    print("--- prompt: 'Tra loi dung mot cau: 2+2 bang may?' ---")
    resp = await chat(ChatRequest(prompt="Trả lời đúng một câu: 2+2 bằng mấy?"))
    print("session_id     :", resp.session_id)
    print("model          :", resp.model)
    print("tools (count)  :", len(resp.tools))
    print("slash (count)  :", len(resp.slash_commands), "->", resp.slash_commands[:15])
    print("num_turns      :", resp.num_turns, "cost:", resp.cost_usd)
    print("is_error       :", resp.is_error, resp.errors)
    print("content        :", [(c.kind, c.text[:120]) for c in resp.content])

    print("\n--- lan 2: resume cung session ---")
    resp2 = await chat(ChatRequest(prompt="Nhân đôi kết quả vừa rồi.", session_id=resp.session_id))
    print("session_id same:", resp2.session_id == resp.session_id)
    print("content        :", [(c.kind, c.text[:120]) for c in resp2.content])


if __name__ == "__main__":
    asyncio.run(main())