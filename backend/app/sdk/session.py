"""Phase 2: một phiên chat = một ClaudeSDKClient sống lâu.

Vì sao có file này?
- `query()` (phase 1) spawn một process mới mỗi lần và kết thúc khi có
  ResultMessage. Không gửi tiếp được message thứ hai trong cùng lượt.
- `ClaudeSDKClient` giữ subprocess sống: connect() một lần, query() nhiều lần,
  nhận message bất cứ lúc nào. Đó là điều kiện để chat + interrupt + HITL.

Kiến trúc:
    WebSocket ──send()──> inbox (asyncio.Queue)
                              │
                        _pump()  ──query()──> Claude Code CLI
                              │
                        receive_messages() ──to_events()──> event sink ──> WebSocket

QUY TẮC VÀNG: chỉ có ĐÚNG MỘT task (`_pump`) được gọi `receive_messages()`.
Task thứ hai đọc cùng reader sẽ cướp message của task còn lại.

Lifecycle:
    start()  -> connect() + spawn _pump
    send()   -> đẩy prompt vào inbox (query() nằm trong _pump, không nằm ở đây,
                để mọi lệnh gửi tới CLI đi tuần tự qua một chỗ)
    stop()   -> đóng inbox, _pump gửi "interrupt", disconnect(), báo sink
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient

from app.config import settings
from app.schemas import ClientCommand, ServerEvent
from app.sdk.events import to_events
from app.sdk.permissions import PermissionBroker

logger = logging.getLogger(__name__)

EventSink = Callable[[ServerEvent], Awaitable[None]]

# thinking_tokens bắn cực nhiều (1 event vài token, hàng trăm/lượt). Đo trên máy:
# ~77 event cho 261 token. UI chỉ cần biết "đang tiến", nên throttle lại.
THINKING_EMIT_EVERY_TOKENS = 25
THINKING_EMIT_EVERY_SECONDS = 0.25


class ChatSession:
    def __init__(self, sink: EventSink, session_id: str | None = None) -> None:
        self.id = session_id or uuid.uuid4().hex
        self._sink = sink
        self._client: ClaudeSDKClient | None = None
        # sdk_session_id = id do Claude Code cấp; cần để resume (phase 7)
        self.sdk_session_id: str | None = None
        self._inbox: asyncio.Queue[ClientCommand] = asyncio.Queue()
        self._pump_task: asyncio.Task[None] | None = None
        self._closed = False
        self._init_sent = False  # CLI gửi init lại mỗi lượt; UI chỉ cần bản đầu
        # Phase 5: broker chờ người dùng duyệt tool (xem sdk/permissions.py).
        self.permissions = PermissionBroker(self._emit, settings.permission_timeout)
        # throttle riêng cho thinking_progress (xem hằng số ở đầu file)
        self._last_thinking_tokens = 0
        self._last_thinking_at = 0.0

    # ---------------------------------------------------------------- options
    def _options(self) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            cwd=settings.workdir,
            model=settings.model,
            permission_mode=settings.permission_mode,  # type: ignore[arg-type]
            allowed_tools=settings.allowed_tools,
            setting_sources=["project"],  # nạp .claude/commands -> slash commands
            can_use_tool=self.permissions.can_use_tool,  # phase 5
        )

    # ---------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        self._client = ClaudeSDKClient(options=self._options())
        await self._client.connect()  # không có prompt -> chỉ mở kết nối
        self._pump_task = asyncio.create_task(self._pump(), name=f"pump-{self.id}")
        await self._emit("ready", await self._server_info())

    async def _server_info(self) -> dict:
        """get_server_info() có sẵn ngay sau connect(), trước lượt đầu tiên.

        Khác init message: nó kèm mô tả và argumentHint cho từng slash command,
        nên UI dựng được palette đầy đủ mà không phải chờ user gõ câu đầu.
        """
        assert self._client is not None
        try:
            info = await self._client.get_server_info() or {}
        except Exception as exc:  # noqa: BLE001 — không chặn session nếu lỗi
            logger.warning("get_server_info failed: %s", exc)
            return {"model": settings.model, "tools": [], "slash_commands": []}
        return {
            "model": settings.model or info.get("model"),
            "cwd": str(settings.workdir),
            "permission_mode": info.get("current_permission_mode", settings.permission_mode),
            # Danh sách tool TỰ CHẠY (không phải toàn bộ tool khả dụng).
            "tools": settings.allowed_tools,
            "slash_commands": info.get("commands", []),
            "output_style": info.get("output_style"),
            "claude_code_version": info.get("claude_code_version"),
        }

    async def stop(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._inbox.put(ClientCommand(type="interrupt"))
        if self._pump_task:
            try:
                # _pump tự gọi disconnect() (đóng subprocess) trong finally.
                await asyncio.wait_for(self._pump_task, timeout=15)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._pump_task.cancel()
        # Để event loop kịp đóng pipe của subprocess trước khi test/loop tắt.
        await asyncio.sleep(0.1)
        self.permissions.deny_all()  # đừng để callback nào treo lại
        await self._emit("system", {"subtype": "session_closed"})

    # ---------------------------------------------------------------- public API
    async def send(self, command: ClientCommand) -> None:
        """Nhận lệnh từ WebSocket. Không await CLI ở đây (xem _pump)."""
        if self._closed:
            return
        await self._inbox.put(command)

    # ---------------------------------------------------------------- internals
    async def _pump(self) -> None:
        """Vòng lặp DUY NHẤT giao tiếp với CLI (xem module docstring)."""
        assert self._client is not None
        try:
            while True:
                command = await self._inbox.get()
                if self._closed or command.type == "interrupt":
                    break
                if command.type == "user_message" and command.text:
                    await self._client.query(command.text)
                    self._last_thinking_tokens = 0  # counter reset mỗi lượt
                    self._last_thinking_at = 0.0

                # Nhận message cho tới ResultMessage = hết một lượt.
                async for msg in self._client.receive_response():
                    for event in to_events(msg):
                        if event.type == "init":
                            self.sdk_session_id = event.session_id
                            if self._init_sent:
                                continue  # bỏ init lặp lại của các lượt sau
                            self._init_sent = True
                        if event.type == "thinking_progress" and not self._should_emit_thinking(
                            int(event.data.get("tokens") or 0)
                        ):
                            continue
                        await self._sink(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — báo lỗi cho UI rồi dừng
            logger.exception("pump failed for session %s", self.id)
            await self._emit("error", {"message": f"{type(exc).__name__}: {exc}"})
        finally:
            if self._client:
                await self._client.disconnect()
                self._client = None
                await asyncio.sleep(0)  # để transport đóng pipe trước khi loop tắt

    async def _emit(self, event_type: str, data: dict) -> None:
        # ServerEvent của pydantic tự validate `type` theo Literal.
        await self._sink(ServerEvent(type=event_type, session_id=self.id, data=data))  # type: ignore[arg-type]

    def _should_emit_thinking(self, tokens: int) -> bool:
        """thinking_tokens là counter LUỸ KẾ trong một lượt (reset mỗi lượt).

        Chỉ gửi khi nhảy thêm >= 25 token hoặc đã qua 250ms — đủ mượt cho
        indicator, không spam WebSocket.
        """
        now = time.monotonic()
        if (
            tokens - self._last_thinking_tokens >= THINKING_EMIT_EVERY_TOKENS
            or now - self._last_thinking_at >= THINKING_EMIT_EVERY_SECONDS
        ):
            self._last_thinking_tokens = tokens
            self._last_thinking_at = now
            return True
        return False