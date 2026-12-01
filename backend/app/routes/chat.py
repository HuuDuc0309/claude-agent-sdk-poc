"""Phase 1: gọi SDK một lần bằng `query()` rồi trả JSON.

Đọc gì ở phase này:
- `query()` là một async iterator; nó CẤT công cho tới khi nhận `ResultMessage`.
- Mỗi message là dataclass: SystemMessage / AssistantMessage / UserMessage /
  ResultMessage. Message gốc từ CLI được SDK parse sẵn thành các class này.
- Muốn multi-turn phải truyền `resume=session_id` — `query()` spawn process mới
  mỗi lần gọi, nên state chỉ giữ được qua session id trên đĩa.

Đây là bản "thô" để bạn thấy SDK trả gì. Phase 2 sẽ thay nó bằng WebSocket +
`ClaudeSDKClient` để có conversation thật và streaming.
"""

from __future__ import annotations

import logging

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    query,
)
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.schemas import ChatRequest, ChatResponse, ClientCommand, ContentItem, ServerEvent
from app.sdk.manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


def _options(session_id: str | None) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        cwd=settings.workdir,
        model=settings.model,
        permission_mode=settings.permission_mode,  # type: ignore[arg-type]
        allowed_tools=settings.allowed_tools,
        resume=session_id,  # None ở lần đầu, id ở các lần sau -> cùng conversation
        # Nạp .claude/commands, CLAUDE.md, settings của thư mục workspace:
        setting_sources=["project"],
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    resp = ChatResponse(session_id=req.session_id or "", content=[])

    async for msg in query(prompt=req.prompt, options=_options(req.session_id)):
        if isinstance(msg, SystemMessage) and msg.subtype == "init":
            resp.session_id = msg.data.get("session_id", resp.session_id)
            resp.model = msg.data.get("model")
            resp.tools = msg.data.get("tools", [])
            resp.slash_commands = msg.data.get("slash_commands", [])

        elif isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    resp.content.append(ContentItem(kind="text", text=block.text))
                elif isinstance(block, ThinkingBlock):
                    resp.content.append(ContentItem(kind="thinking", text=block.thinking))
                elif isinstance(block, ToolUseBlock):
                    resp.content.append(
                        ContentItem(kind="tool_use", text=f"{block.name}: {block.input}")
                    )

        elif isinstance(msg, UserMessage):
            # Kết quả tool được gửi lại dưới dạng UserMessage chứa ToolResultBlock.
            if isinstance(msg.content, list):
                for block in msg.content:
                    if isinstance(block, ToolResultBlock):
                        resp.content.append(
                            ContentItem(kind="tool_result", text=str(block.content)[:2000])
                        )

        elif isinstance(msg, ResultMessage):
            resp.session_id = msg.session_id
            resp.result = msg.result
            resp.cost_usd = msg.total_cost_usd
            resp.duration_ms = msg.duration_ms
            resp.num_turns = msg.num_turns
            resp.is_error = msg.is_error
            resp.errors = msg.errors or []

    return resp


# ---------------------------------------------------------------------------
# Phase 2 — WebSocket, mỗi kết nối = một ChatSession sống lâu
# ---------------------------------------------------------------------------
@router.get("/sessions")
async def list_sessions() -> list[dict]:
    return [{"id": s.id, "sdk_session_id": s.sdk_session_id} for s in manager.all()]


@router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
    """Bất đồng bộ hai chiều trên một kết nối.

    Vòng đọc (client -> server) là một task riêng, chạy song song với _pump
    của session. Nếu để _pump vừa đọc WebSocket vừa đọc SDK, message tool
    result sẽ bị giữ lại cho tới khi người dùng gõ tiếp — không được.
    """
    await websocket.accept()

    async def sink(event: ServerEvent) -> None:
        await websocket.send_json(event.model_dump())

    session = await manager.create(sink)
    try:
        while True:
            raw = await websocket.receive_json()
            command = ClientCommand.model_validate(raw)

            # Permission response đi thẳng tới broker, KHÔNG qua inbox:
            # trong lúc một lượt đang chạy, _pump đang bận bên trong
            # receive_response() nên sẽ không đọc inbox kịp.
            if command.type == "permission_response":
                if command.request_id:
                    session.permissions.resolve(
                        command.request_id,
                        command.behavior or "deny",
                        command.message,
                    )
                continue

            await session.send(command)
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        logger.exception("websocket loop failed")
    finally:
        session.permissions.deny_all("Phiên đã đóng.")
        await manager.close(session.id)