# Tổng quan: Agent SDK là gì và tại sao kiến trúc như vậy

## 1. Claude Agent SDK không phải là HTTP API

Ba thứ dễ nhầm:

| Thứ | Bạn có gì | Ai chạy vòng lặp agent |
|---|---|---|
| **Messages API** (`anthropic`) | Một hàm gọi model | Bạn tự viết `while stop_reason == "tool_use"` |
| **Tool Runner** (`client.beta.messages.tool_runner`) | SDK chạy vòng lặp cho *tool bạn định nghĩa* | SDK, nhưng chỉ với tool của bạn |
| **Claude Agent SDK** (`claude-agent-sdk`) | **Toàn bộ Claude Code** đóng gói thành thư viện | Claude Code CLI (chạy như subprocess) |

Repo này dùng cái thứ ba. Nghĩa là:

```
Ứng dụng Python của bạn
   └─ claude-agent-sdk  ──spawn & nói chuyện qua stdio──►  claude (CLI)
                                                              └─► Anthropic API
```

CLI mới là thứ chạy tool, đọc file, chạy bash, nén context... Python của bạn
đứng ngoài, **điều khiển** CLI qua một giao thức JSON hai chiều trên stdio.

Hệ quả quan trọng:

- Mỗi phiên chat = **một subprocess `claude`**. 10 phiên = 10 process.
- Agent chỉ thấy thư mục `cwd` mà bạn cấu hình (ở đây là `workspace/`).
- Mọi thứ CLI biết (danh sách tool, slash command, model, permission mode)
  đều phải **hỏi CLI** — không có API HTTP nào để tra.

## 2. Hai cách gọi SDK

### `query()` — một lần, một process

```python
async for message in query(prompt="2+2?", options=opts):
    ...
```

- Spawn process, gửi prompt, nhận message cho tới `ResultMessage`, process chết.
- Muốn nói tiếp? Phải `resume=<session_id>` → process mới, nạp lại lịch sử từ đĩa.
- Dùng khi: một tác vụ độc lập, kiểu "serverless".

Phase 1 dùng cách này **để bạn thấy nguyên liệu thô**.

### `ClaudeSDKClient` — sống lâu, nhiều lượt

```python
async with ClaudeSDKClient(options=opts) as client:
    await client.query("câu 1")
    async for m in client.receive_response(): ...
    await client.query("câu 2")          # cùng process, cùng context
    async for m in client.receive_response(): ...
    await client.interrupt()              # dừng giữa chừng được
```

- `connect()` một lần, `query()` nhiều lần.
- Có `interrupt()`, `set_permission_mode()`, `get_server_info()`...
- **Đây là nền của mọi thứ từ Phase 2 trở đi.** Không có nó thì không làm
  được chat thật, không làm được human-in-the-loop.

## 3. Bốn khối xếp chồng

```
┌────────────────────────────────────────────────────────────┐
│  UI (React)          — chỉ render state, không biết SDK    │
├────────────────────────────────────────────────────────────┤
│  Wire protocol       — ServerEvent / ClientCommand (pydantic,
│                        và types.ts bên FE: phải khớp nhau)  │
├────────────────────────────────────────────────────────────┤
│  Session layer       — 1 ChatSession/WS, 1 pump task,      │
│  (app/sdk/*)           event mapping, permission broker     │
├────────────────────────────────────────────────────────────┤
│  Claude Agent SDK    — ClaudeSDKClient, message types      │
└────────────────────────────────────────────────────────────┘
```

Lý do tách lớp như vậy:

1. **UI không import SDK.** Frontend TypeScript không thể dùng SDK Python,
   nên ranh giới tự nhiên là wire protocol. Đổi SDK thì chỉ sửa `sdk/events.py`.
2. **`to_events()` là điểm dịch duy nhất.** Mọi hiểu biết về "SDK trả gì"
   nằm ở một file. Đây là file bạn nên đọc kỹ nhất.
3. **Session tách khỏi route.** WebSocket chỉ là một *cách* gắn vào session.
   Sau này muốn thêm HTTP/SSE/CLI thì tái dùng `ChatSession`.

## 4. Bảng message của SDK (bản đồ tra cứu)

Đây là toàn bộ những gì SDK có thể đẩy ra. Phase 1–2 đi qua gần hết.

| Message (class) | Ý nghĩa | Trong repo → event |
|---|---|---|
| `SystemMessage(subtype="init")` | Handshake: model, tools, slash_commands, cwd | `init` |
| `SystemMessage("thinking_tokens")` | Ping tiến độ thinking (rất nhiều) | `thinking_progress` |
| `SystemMessage(khác)` | compact_boundary, status… | `system` |
| `AssistantMessage` | Text / thinking / tool_use của model | `assistant_text` / `thinking` / `tool_use` |
| `UserMessage` | **Kết quả tool** trả về (ToolResultBlock) | `tool_result` |
| `ResultMessage` | Hết lượt: cost, duration, num_turns | `result` |
| `RateLimitEvent` | Bị giới hạn tốc độ | `rate_limit` |
| `StreamEvent` | Token-level stream (Phase 8) | `stream_delta` |

> **Điểm dễ sai nhất:** kết quả tool *không* nằm trong `AssistantMessage`.
> Nó đến ở `UserMessage`. Hai bên ghép cặp bằng `tool_use_id`. Phase 3 sẽ
> thấy điều này có hệ quả trực tiếp lên UI.

## 5. “Quy tắc vàng” của cả repo

> **Chỉ có đúng MỘT task được gọi `receive_messages()` / `receive_response()`
> trên một `ClaudeSDKClient`.**

Hai task cùng đọc reader sẽ **cướp message của nhau** — CLI chỉ gửi mỗi
message một lần. Vì vậy repo này có đúng một `_pump` cho mỗi phiên
(xem [phase-2-websocket.md](phase-2-websocket.md)).

Đây cũng là lý do Phase 5 phải có thiết kế riêng: khi `_pump` đang bận bên
trong `receive_response()` suốt một lượt, **câu trả lời duyệt tool không thể
đi qua hàng đợi của `_pump`** — nó phải đi thẳng tới broker.

## 6. Đọc tiếp

Bắt đầu [phase-0-scaffold.md](phase-0-scaffold.md), hoặc nhảy thẳng tới
[phase-5-hitl.md](phase-5-hitl.md) nếu bạn chỉ quan tâm human-in-the-loop.