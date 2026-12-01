"""Smoke test Phase 2 chạy với uvicorn thật + websocket client thật.

Chạy: python tools/smoke_phase2_uvicorn.py
Script tự bật uvicorn, nói chuyện qua ws://127.0.0.1:8765/api/ws/chat, rồi tắt.
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parents[1]
PORT = 8765


async def talk() -> None:
    uri = f"ws://127.0.0.1:{PORT}/api/ws/chat"
    for attempt in range(60):
        try:
            ws = await websockets.connect(uri)
            break
        except OSError:
            await asyncio.sleep(0.5)
    else:
        raise SystemExit("server did not start")

    async with ws:
        ready = json.loads(await ws.recv())
        print("ready:", ready["type"])

        await ws.send(json.dumps({"type": "user_message", "text": "Say hi in 3 words."}))
        counts: dict[str, int] = {}
        while True:
            event = json.loads(await ws.recv())
            counts[event["type"]] = counts.get(event["type"], 0) + 1
            if event["type"] == "result":
                print("result:", event["data"]["num_turns"], "turn(s)")
                break
        print("events:", counts)


def main() -> None:
    env = os.environ.copy()
    env.setdefault("AGENT_MODEL", "high[1m]")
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
        asyncio.run(asyncio.sleep(0))  # cho websocket đóng hẳn
    finally:
        server.terminate()
        try:
            log = server.communicate(timeout=20)[0]
        except subprocess.TimeoutExpired:
            server.kill()
            log = server.communicate()[0]
        noisy = [line for line in log.splitlines() if "unclosed" in line or "closed pipe" in line]
        print("\n--- server teardown warnings:", len(noisy))
        for line in noisy[:5]:
            print(line)
        print("--- errors:", [line for line in log.splitlines() if "Traceback" in line][:3])


if __name__ == "__main__":
    main()