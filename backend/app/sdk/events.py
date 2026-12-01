"""Chuyển message của SDK thành ServerEvent cho frontend.

File này là chỗ nên đọc kỹ nhất ở phase 2 — nó chỉ ra chính xác SDK trả gì.

Bảng ánh xạ (SDK 0.2.x):

    SystemMessage(subtype="init")      -> "init"        tools, slash_commands, model, cwd...
    SystemMessage("thinking_tokens")   -> "thinking_progress"  chỉ tiến độ thinking
    SystemMessage(khác)                -> "system"      compact_boundary, status...
    AssistantMessage                   -> "assistant_text" / "thinking" / "tool_use"
    UserMessage (chứa ToolResultBlock) -> "tool_result"
    ResultMessage                      -> "result"      cost, duration, turns, session_id
    RateLimitEvent                     -> "rate_limit"
    StreamEvent                        -> "stream_delta"  (phase 8)

Ghi chú quan trọng:
- ALL text của agent (kể cả text xen giữa các tool call) đến ở AssistantMessage.
- Kết quả tool KHÔNG nằm trong AssistantMessage; nó đến ở UserMessage dưới dạng
  ToolResultBlock, ghép cặp với ToolUseBlock bằng `tool_use_id`.
"""

from __future__ import annotations

from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    RateLimitEvent,
    ResultMessage,
    StreamEvent,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

from app.schemas import ServerEvent


def _preview(value: Any, limit: int = 4000) -> str:
    text = value if isinstance(value, str) else str(value)
    return text if len(text) <= limit else text[:limit] + f"\n… (+{len(text) - limit} chars)"


def to_events(msg: Any) -> list[ServerEvent]:
    """Một message SDK có thể sinh nhiều event (mỗi content block một event)."""

    if isinstance(msg, SystemMessage):
        if msg.subtype == "init":
            data = msg.data
            return [
                ServerEvent(
                    type="init",
                    session_id=data.get("session_id"),
                    data={
                        "model": data.get("model"),
                        "cwd": data.get("cwd"),
                        "permission_mode": data.get("permissionMode"),
                        "tools": data.get("tools", []),
                        "slash_commands": data.get("slash_commands", []),
                        "agents": data.get("agents", []),
                        "mcp_servers": data.get("mcp_servers", []),
                        "claude_code_version": data.get("claude_code_version"),
                    },
                )
            ]
        # "thinking_tokens" là ping tiến độ (rất nhiều mỗi lượt), không phải nội dung.
        if msg.subtype == "thinking_tokens":
            return [
                ServerEvent(
                    type="thinking_progress",
                    data={"tokens": msg.data.get("estimated_tokens", 0)},
                )
            ]
        return [ServerEvent(type="system", data={"subtype": msg.subtype, **msg.data})]

    if isinstance(msg, AssistantMessage):
        events: list[ServerEvent] = []
        for block in msg.content:
            if isinstance(block, TextBlock):
                events.append(
                    ServerEvent(type="assistant_text", data={"text": block.text, "model": msg.model})
                )
            elif isinstance(block, ThinkingBlock):
                events.append(ServerEvent(type="thinking", data={"text": block.thinking}))
            elif isinstance(block, ToolUseBlock):
                events.append(
                    ServerEvent(
                        type="tool_use",
                        data={"id": block.id, "name": block.name, "input": block.input},
                    )
                )
        return events

    if isinstance(msg, UserMessage):
        events = []
        if isinstance(msg.content, list):
            for block in msg.content:
                if isinstance(block, ToolResultBlock):
                    events.append(
                        ServerEvent(
                            type="tool_result",
                            data={
                                "tool_use_id": block.tool_use_id,
                                "is_error": bool(block.is_error),
                                "content": _preview(block.content),
                            },
                        )
                    )
        return events

    if isinstance(msg, ResultMessage):
        return [
            ServerEvent(
                type="result",
                session_id=msg.session_id,
                data={
                    "subtype": msg.subtype,
                    "is_error": msg.is_error,
                    "result": msg.result,
                    "duration_ms": msg.duration_ms,
                    "duration_api_ms": msg.duration_api_ms,
                    "num_turns": msg.num_turns,
                    "cost_usd": msg.total_cost_usd,
                    "usage": msg.usage,
                    "errors": msg.errors or [],
                    "permission_denials": msg.permission_denials or [],
                },
            )
        ]

    if isinstance(msg, RateLimitEvent):
        info = getattr(msg, "rate_limit_info", None)
        return [
            ServerEvent(
                type="rate_limit",
                data={"status": getattr(info, "status", None), "type": getattr(info, "type", None)},
            )
        ]

    if isinstance(msg, StreamEvent):  # phase 8
        return []

    return []