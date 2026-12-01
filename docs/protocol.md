# Wire protocol — đặc tả tra cứu

Hai bên phải khớp nhau:

- `backend/app/schemas.py` (pydantic — nguồn chuẩn cho backend)
- `frontend/src/types.ts` (TypeScript — *bản sao*, không tự sinh)

> Sửa một bên thì **sửa cả hai**. Đây là cái giá của việc không dùng codegen;
> bù lại, protocol rất nhỏ và đọc được bằng mắt.

## 1. Envelope

Mọi message server → client:

```json
{ "type": "assistant_text", "session_id": "…", "data": { … } }
```

Mọi message client → server:

```json
{ "type": "user_message", "text": "…" }
```

## 2. Server → Client events

| `type` | Khi nào | `data` (các field chính) |
|---|---|---|
| `ready` | ngay sau `connect()` | `model`, `cwd`, `permission_mode`, `tools`, `slash_commands[{name,description,argumentHint,builtin}]`, `output_style`, `claude_code_version` |
| `init` | `SystemMessage(init)` của lượt đầu | `model`, `cwd`, `permission_mode`, `tools`, `slash_commands[string]`, `agents`, `mcp_servers`, `claude_code_version` |
| `assistant_text` | `TextBlock` | `text`, `model` |
| `thinking` | `ThinkingBlock` | `text` |
| `tool_use` | `ToolUseBlock` | `id`, `name`, `input` |
| `tool_result` | `ToolResultBlock` trong `UserMessage` | `tool_use_id`, `is_error`, `content` (string, cắt 4000 ký tự) |
| `result` | `ResultMessage` | `subtype`, `is_error`, `result`, `duration_ms`, `duration_api_ms`, `num_turns`, `cost_usd`, `usage`, `errors`, `permission_denials` |
| `thinking_progress` | `SystemMessage(thinking_tokens)`, **đã throttle** | `tokens` (luỹ kế trong lượt) |
| `system` | `SystemMessage` khác | `subtype`, … |
| `permission_request` | tool chờ duyệt | `request_id`, `tool_name`, `tool_input`, `title`, `description`, `blocked_path`, `agent_id` |
| `permission_resolved` | có quyết định (người dùng / timeout / đóng tab) | `request_id`, `behavior` (`allow` \| `deny`) |
| `rate_limit` | `RateLimitEvent` | `status`, `type` |
| `error` | `_pump` gặp exception | `message` |
| `stream_delta` | *Phase 8* | *chưa có* |

### Thứ tự trong một lượt (bình thường, có tool)

```
init            (chỉ lượt đầu)
assistant_text  (có thể nhiều, xen giữa các tool)
tool_use        ┐
[permission_request] ─ chỉ khi tool cần duyệt
[permission_resolved]
tool_result     ┘ ghép theo tool_use_id
assistant_text
… (lặp)
result          ← ranh giới lượt, LUÔN cuối cùng
```

## 3. Client → Server commands

| `type` | Field | Ghi chú |
|---|---|---|
| `user_message` | `text` | prompt hoặc slash command (`"/context"`) |
| `interrupt` | — | dừng lượt đang chạy |
| `permission_response` | `request_id`, `behavior` (`allow`/`deny`), `message?` | **đi thẳng tới broker, không qua inbox** (xem Phase 5) |

## 4. Ràng buộc & bất biến

1. **Một `result` đóng một lượt.** Sau `result`, `activeTurn = null`.
2. **`tool_result.tool_use_id` luôn là `id` của một `tool_use` trước đó.**
   Không dùng thứ tự để ghép — tool có thể chạy song song.
3. **`permission_request` luôn đi kèm một `permission_resolved`** (kể cả khi
   timeout hay đóng tab). Broker đảm bảo bằng `finally`.
4. **`init` chỉ gửi một lần** (backend lọc bản lặp của các lượt sau).
5. **`thinking_progress` đã throttle** (~10/lượt). Đừng giả định mỗi token
   có một event.
6. `content` trong `tool_result` bị cắt ở **4000 ký tự** để không làm phình
   WebSocket. Output dài hơn cần lazy-load (chưa làm).

## 5. Cách thêm một event mới (checklist)

1. Thêm literal vào `EventType` trong `backend/app/schemas.py`.
2. Thêm nhánh trong `backend/app/sdk/events.py::to_events`.
3. Thêm literal vào `EventType` trong `frontend/src/types.ts`.
4. Thêm `case` trong `frontend/src/hooks/useChatSession.ts`.
5. (nếu Phase 6) thêm kiểu hiển thị + component.
6. Chạy lại smoke test của phase liên quan.