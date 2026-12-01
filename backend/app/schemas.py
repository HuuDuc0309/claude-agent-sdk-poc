"""Định nghĩa contract giữa backend và frontend.

Đây là "wire protocol" — mọi thứ gửi qua WebSocket/HTTP phải qua các model này.
Frontend giữ file tương ứng ở `frontend/src/types.ts`; sửa một bên thì sửa cả hai.

Phase 1 chỉ dùng `ChatRequest` / `ChatResponse` (HTTP một lần).
Phase 2+ thêm `ServerEvent` / `ClientCommand` cho WebSocket.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------
# Phase 1 — HTTP one-shot
# --------------------------------------------------------------------------
class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, description="Câu hỏi hoặc lệnh slash, vd. '/help'")
    session_id: str | None = Field(
        default=None,
        description="Truyền id trả về từ lần gọi trước để nói tiếp cùng cuộc trò chuyện.",
    )


class ContentItem(BaseModel):
    """Một khối nội dung gọn để hiển thị."""

    kind: Literal["text", "thinking", "tool_use", "tool_result"]
    text: str = ""


class ChatResponse(BaseModel):
    session_id: str
    model: str | None = None
    content: list[ContentItem] = []
    result: str | None = None
    cost_usd: float | None = None
    duration_ms: int | None = None
    num_turns: int | None = None
    is_error: bool = False
    errors: list[str] = []
    tools: list[str] = []
    slash_commands: list[str] = []


# --------------------------------------------------------------------------
# Phase 2+ — WebSocket event envelope
# --------------------------------------------------------------------------
EventType = Literal[
    "ready",              # session sẵn sàng
    "init",               # SystemMessage(init): tools, slash_commands, model...
    "assistant_text",     # TextBlock trong AssistantMessage
    "thinking",           # ThinkingBlock
    "tool_use",           # ToolUseBlock
    "tool_result",        # ToolResultBlock (nằm trong UserMessage)
    "result",             # ResultMessage: cost, duration, turns
    "error",              # lỗi phía backend
    "permission_request",  # phase 5: tool chờ duyệt
    "permission_resolved",  # phase 5: đã có quyết định
    "hook_event",         # phase 6
    "stream_delta",       # phase 8
    "system",             # SystemMessage khác init (compact_boundary, status...)
    "thinking_progress",  # thinking_tokens: chỉ tiến độ, không phải nội dung
    "rate_limit",         # RateLimitEvent
]


class ServerEvent(BaseModel):
    """Một sự kiện backend → frontend."""

    type: EventType
    session_id: str | None = None
    data: dict[str, Any] = {}


class ClientCommand(BaseModel):
    """Một lệnh frontend → backend (Phase 2)."""

    type: Literal["user_message", "interrupt", "permission_response"]
    text: str | None = None
    request_id: str | None = None
    behavior: Literal["allow", "deny"] | None = None
    message: str | None = None