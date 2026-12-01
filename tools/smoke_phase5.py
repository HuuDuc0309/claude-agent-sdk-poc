"""Smoke test Phase 5: human-in-the-loop qua WebSocket that.

Chay: python tools/smoke_phase5.py
- Luot 1: DENY  -> agent phai nhan duoc ly do tu choi.
- Luot 2: ALLOW -> tool chay binh thuong.
Yeu cau: Write KHONG nam trong AGENT_ALLOWED_TOOLS.
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parents[1]
PORT = 8766
WORKSPACE = ROOT / "workspace"
TARGET = WORKSPACE / "hitl-test.txt"


async def run_turn(ws, prompt: str, decision: str) -> dict:
    print(f"\n=== prompt={prompt!r}  decision={decision} ===")
    await ws.send(json.dumps({"type": "user_message", "text": prompt}))
    resolved = False
    counts: dict[str, int] = {}
    while True:
        event = json.loads(await ws.recv())
        counts[event["type"]] = counts.get(event["type"], 0) + 1

        if event["type"] == "permission_request":
            data = event["data"]
            print(f"  permission_request: {data['tool_name']} {json.dumps(data['tool_input'])[:80]}")
            print(f"  -> UI quyet dinh: {decision}")
            await ws.send(
                json.dumps(
                    {
                        "type": "permission_response",
                        "request_id": data["request_id"],
                        "behavior": decision,
                        "message": "Thu nghiem tu dong" if decision == "deny" else None,
                    }
                )
            )
        elif event["type"] == "permission_resolved":
            resolved = True
            print("  permission_resolved:", event["data"]["behavior"])
        elif event["type"] == "tool_result":
            print("  tool_result:", event["data"]["content"][:100].replace("\n", " "))
        elif event["type"] == "assistant_text":
            print("  text:", event["data"]["text"][:140].replace("\n", " "))
        elif event["type"] == "result":
            print("  result: turns=", event["data"]["num_turns"])
            break

    print("  events:", counts, "| permission round-trip:", resolved)
    return counts


async def talk() -> None:
    uri = f"ws://127.0.0.1:{PORT}/api/ws/chat"
    for _ in range(60):
        try:
            ws = await websockets.connect(uri)
            break
        except OSError:
            await asyncio.sleep(0.5)
    else:
        raise SystemExit("server did not start")

    async with ws:
        json.loads(await ws.recv())  # ready

        # Luot 1: tu choi -> file KHONG duoc tao.
        await run_turn(
            ws,
            f"Tạo file {TARGET.name} với nội dung 'hello'. Dùng tool Write.",
            "deny",
        )
        print("  file ton tai sau khi deny:", TARGET.exists())

        # Luot 2: cho phep -> file duoc tao.
        await run_turn(
            ws,
            f"Thử tạo lại file {TARGET.name} với nội dung 'hello'. Dùng tool Write.",
            "allow",
        )
        print("  file ton tai sau khi allow:", TARGET.exists())


def main() -> None:
    if TARGET.exists():
        TARGET.unlink()
    env = os.environ.copy()
    env.setdefault("AGENT_MODEL", "high[1m]")
    env["AGENT_ALLOWED_TOOLS"] = "Read,Glob,Grep"  # Write phai cho duyet
    env["PYTHONPATH"] = str(ROOT / "backend")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)],
        cwd=ROOT / "backend",
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        asyncio.run(talk())
    finally:
        server.terminate()
        try:
            log = server.communicate(timeout=20)[0]
        except subprocess.TimeoutExpired:
            server.kill()
            log = server.communicate()[0]
        errors = [ln for ln in log.splitlines() if "Traceback" in ln or "ERROR" in ln]
        print("\n--- server errors:", len(errors))
        for line in errors[:6]:
            print(line)


if __name__ == "__main__":
    main()