"""Smoke test Phase 2: WebSocket that, 2 luot, kiem tra event mapping.

Chay: python tools/smoke_phase2.py   (can Claude Code CLI da login)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def run_turn(ws, prompt: str, label: str) -> dict:
    print(f"\n=== {label}: {prompt!r} ===")
    ws.send_json({"type": "user_message", "text": prompt})
    counts: dict[str, int] = {}
    result = None
    while True:
        event = ws.receive_json()
        counts[event["type"]] = counts.get(event["type"], 0) + 1
        if event["type"] == "init":
            d = event["data"]
            print(f"  init: model={d['model']} tools={len(d['tools'])} slash={len(d['slash_commands'])}")
        elif event["type"] == "tool_use":
            print(f"  tool_use: {event['data']['name']} {json.dumps(event['data']['input'])[:90]}")
        elif event["type"] == "assistant_text":
            print(f"  text: {event['data']['text'][:120]}")
        elif event["type"] == "system":
            print(f"  system payload: {json.dumps(event['data'])[:200]}")
        elif event["type"] == "result":
            result = event["data"]
            print(f"  result: turns={result['num_turns']} cost=${result['cost_usd']}")
        if event["type"] == "result":
            break
    print("  event counts:", counts)
    return result


def main() -> None:
    with TestClient(app) as client:
        with client.websocket_connect("/api/ws/chat") as ws:
            ready = ws.receive_json()
            print("ready:", ready["type"], ready["data"])
            run_turn(ws, "Dùng tool Read để đọc file README.md trong thư mục hiện tại, "
                         "rồi trả lời tóm tắt 1 câu.", "turn 1: tool use")
            run_turn(ws, "Vừa đọc file tên gì?", "turn 2: same session")

        sessions = client.get("/api/sessions").json()
        print("\nsessions after disconnect:", sessions)


if __name__ == "__main__":
    main()