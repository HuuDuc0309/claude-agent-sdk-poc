"""Phase 5: human-in-the-loop — chặn tool lại để người dùng duyệt.

Cơ chế của SDK:
- `ClaudeAgentOptions(can_use_tool=...)` biến mọi tool KHÔNG nằm trong
  `allowed_tools` thành một control request gửi về Python.
- Callback chạy trong task RIÊNG của SDK (không phải `_pump`), nên nó `await`
  Future vô tư mà không chặn việc đọc message. Đây là lý do UI vẫn nhận được
  text/thinking đã stream trong lúc chờ duyệt.
- Trả `PermissionResultAllow` / `PermissionResultDeny` là CLI chạy tiếp hoặc
  bỏ tool (kèm lý do cho model đọc).

Luồng dữ liệu:

    CLI --can_use_tool--> PermissionBroker ──emit("permission_request")──> UI
                                   │                                        │
                                   │   <---- resolve(request_id, behavior) ─┘
                                   ▼
                          Future.set_result(...)  -> callback return -> CLI

Lưu ý: `resolve()` được gọi TRỰC TIẾP từ vòng đọc WebSocket, không qua inbox
của session (xem routes/chat.py) — vì `_pump` đang bận bên trong
`receive_response()` suốt lượt chạy.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from claude_agent_sdk import (
    PermissionResult,
    PermissionResultAllow,
    PermissionResultDeny,
    ToolPermissionContext,
)

logger = logging.getLogger(__name__)

EmitFn = Callable[[str, dict], Awaitable[None]]


@dataclass
class PendingApproval:
    """Một yêu cầu đang chờ người dùng bấm Allow/Deny."""

    request_id: str
    tool_name: str
    tool_input: dict
    future: asyncio.Future[PermissionResult] = field(repr=False)


class PermissionBroker:
    def __init__(self, emit: EmitFn, timeout: float) -> None:
        self._emit = emit
        self._timeout = timeout
        self._pending: dict[str, PendingApproval] = {}

    @property
    def pending(self) -> list[PendingApproval]:
        return list(self._pending.values())

    async def can_use_tool(
        self,
        tool_name: str,
        tool_input: dict,
        context: ToolPermissionContext,
    ) -> PermissionResult:
        """Callback SDK gọi. Đứng chờ cho tới khi UI trả lời hoặc hết giờ."""
        request_id = context.tool_use_id or uuid.uuid4().hex
        future: asyncio.Future[PermissionResult] = (
            asyncio.get_running_loop().create_future()
        )
        self._pending[request_id] = PendingApproval(
            request_id=request_id,
            tool_name=tool_name,
            tool_input=tool_input,
            future=future,
        )

        await self._emit(
            "permission_request",
            {
                "request_id": request_id,
                "tool_name": tool_name,
                # Có thể None khi CLI không cung cấp (vd. agent con).
                "tool_input": tool_input,
                "title": context.title,
                "description": context.description,
                "blocked_path": context.blocked_path,
                "agent_id": context.agent_id,
            },
        )

        try:
            result = await asyncio.wait_for(future, timeout=self._timeout)
        except asyncio.TimeoutError:
            logger.info("approval %s timed out", request_id)
            result = PermissionResultDeny(
                message=f"Người dùng không trả lời trong {self._timeout:.0f}s."
            )
        finally:
            self._pending.pop(request_id, None)

        await self._emit(
            "permission_resolved",
            {"request_id": request_id, "behavior": result.behavior},
        )
        return result

    def resolve(
        self,
        request_id: str,
        behavior: str,
        message: str | None = None,
    ) -> bool:
        """UI trả lời. Trả True nếu có request đang chờ được giải quyết."""
        pending = self._pending.get(request_id)
        if pending is None or pending.future.done():
            logger.warning("no pending approval for %s", request_id)
            return False

        if behavior == "allow":
            # Giữ nguyên input model đề xuất. `updated_input` cho phép sửa
            # (vd. chèn timeout vào lệnh) trước khi CLI chạy — bài tập mở rộng.
            pending.future.set_result(
                PermissionResultAllow(updated_input=pending.tool_input)
            )
        else:
            pending.future.set_result(
                PermissionResultDeny(
                    message=message or "Người dùng đã từ chối thao tác này."
                )
            )
        return True

    def deny_all(self, reason: str = "Phiên đã đóng.") -> None:
        for pending in list(self._pending.values()):
            if not pending.future.done():
                pending.future.set_result(PermissionResultDeny(message=reason))