# Phase 2 — Phiên chat sống lâu + WebSocket

> **Tag:** `phase-2-websocket`
> **Commit:** `phase 2: long-lived ClaudeSDKClient + WebSocket chat`
> **Mục tiêu:** Thay `query()` bằng `ClaudeSDKClient` giữ một process sống,
> có một *pump* duy nhất đọc SDK, và expose nó qua WebSocket.

Đây là **phase quan trọng nhất** của phần backend. Nếu chỉ đọc một file,
logic khó nhất (task ownership, thứ tự message) nằm ở đây.

## 2.1 File tạo ra

```
backend/app/sdk/events.py     ← SDK message → ServerEvent  (file nên đọc kỹ)
backend/app/sdk/session.py    ← ChatSession: connect + pump + inbox
backend/app/sdk/manager.py    ← vòng đời nhiều phiên
backend/app/routes/chat.py    ← thêm @router.websocket("/ws/chat")
backend/app/schemas.py        ← ClientCommand, ServerEvent
tools/smoke_phase2.py         ← WS qua TestClient
tools/smoke_phase2_uvicorn.py ← WS qua uvicorn thật
```

## 2.2 Ba khác biệt so với Phase 1

| Khía cạnh | `query()` | `ClaudeSDKClient` |
|---|---|---|
| Process | mới mỗi lần | **một**, sống tới `disconnect()` |
| Nhận message | tới `ResultMessage` thì hết | `receive_response()` tới `ResultMessage`; `receive_messages()` chạy mãi |
| Gửi lượt tiếp | `resume=` trên `query()` mới | `client.query()` trên **cùng** client |
| Interrupt | không | `await client.interrupt()` |
| Thông tin phiên | chỉ qua init message | `await client.get_server_info()` (Phase 4) |

`ClaudeSDKClient` là context manager async, nhưng ở đây ta **không** dùng
`async with` vì phiên sống dài hơn một khối `with`: ta giữ nó trong
`ChatSession`, gọi `connect()` / `disconnect()` tường minh.

## 2.3 Kiến trúc một phiên — đọc `sdk/session.py`

```
WebSocket ──command──► send() ──► inbox (asyncio.Queue)
                                      │
                                  _pump()  ──query()──►  CLI
                                      │
                              receive_response() ──to_events()──► sink ──► WebSocket
```

Ba nhiệm vụ tách biệt, và **đó là điểm mấu chốt**:

1. **Vòng đọc WebSocket** (`routes/chat.py`) — nhận lệnh từ UI.
2. **`_pump`** (`session.py`) — người duy nhất nói chuyện với CLI.
3. **`sink`** — gửi event ra WebSocket.

### Vì sao phải qua inbox?

Nếu `send()` gọi `self._client.query()` trực tiếp từ vòng đọc WebSocket,
có hai nguồn cùng ghi vào CLI và cùng muốn `receive_response()` → tranh chấp.
Đưa mọi lệnh vào **một** hàng đợi, để `_pump` xử lý tuần tự:

```python
while True:
    command = await self._inbox.get()
    if self._closed or command.type == "interrupt":
        break
    if command.type == "user_message" and command.text:
        await self._client.query(command.text)

    async for msg in self._client.receive_response():   # ← chỉ _pump gọi
        ...
```

### Quy tắc vàng (nhấn lần nữa)

`receive_response()` / `receive_messages()` **là các reader độc quyền**. Nếu
có task thứ hai cũng gọi, mỗi message chỉ đến một trong hai → event bị thất
lạc ngẫu nhiên. Repo này bảo đảm chỉ `_pump` gọi.

### Vì sao `receive_response()` chứ không `receive_messages()`?

- `receive_response()` tự dừng sau `ResultMessage` → kết thúc đúng một lượt,
  `_pump` quay lại chờ lệnh kế tiếp trong inbox.
- `receive_messages()` chạy vô hạn → phải tự phát hiện ranh giới lượt, phức
  tạp hơn mà không cần thiết.

## 2.4 `events.py` — điểm dịch duy nhất

Đây là file nên đọc kỹ nhất. Nó nói chính xác SDK trả gì:

```python
SystemMessage("init")              -> "init"            (tools, slash_commands, …)
SystemMessage("thinking_tokens")   -> "thinking_progress"
SystemMessage(khác)                -> "system"
AssistantMessage(TextBlock)        -> "assistant_text"
AssistantMessage(ThinkingBlock)    -> "thinking"
AssistantMessage(ToolUseBlock)     -> "tool_use"
UserMessage(ToolResultBlock)       -> "tool_result"     ← ghép theo tool_use_id
ResultMessage                      -> "result"          (cost, turns, session_id)
```

Một message có thể sinh **nhiều** event (ví dụ một AssistantMessage chứa cả
text và hai tool_use). Vì vậy `to_events(msg) -> list[ServerEvent]`.

## 2.5 Cạm bẫy — và cách repo này đã sửa

### (a) `init` bị gửi lại mỗi lượt

CLI gửi `SystemMessage(init)` **mỗi lượt**, không chỉ lượt đầu. Nếu cứ
forward, UI sẽ reset trạng thái phiên mỗi lần. Sửa:

```python
if event.type == "init":
    self.sdk_session_id = event.session_id
    if self._init_sent:
        continue          # bỏ init lặp lại
    self._init_sent = True
```

### (b) `thinking_tokens` bắn hàng trăm event

Đo được **492 event trong một lượt** khi chạy Phase 5. Chúng chỉ là ping tiến
độ (counter luỹ kế, reset mỗi lượt — đã kiểm chứng: turn 1 max 106, turn 2
max 261, không có chỗ nào giảm). Forward hết lên WebSocket là lãng phí. Sửa
bằng throttle (thêm ở Phase 5):

```python
# chỉ gửi khi nhảy thêm >= 25 token HOẶC đã qua 250ms
def _should_emit_thinking(self, tokens: int) -> bool: ...
```

Kết quả: từ 492 xuống còn khoảng 10 event/lượt — UI vẫn mượt.

### (c) “unclosed transport” khi thoát

Ban đầu `TestClient` in cảnh báo `BaseSubprocessTransport.__del__` và
`I/O operation on closed pipe`. Kiểm tra từng bước:

- SDK thuần (`connect` + `disconnect`, không query): **không** leak.
- `ChatSession` chạy thuần Python (không FastAPI): **không** leak.
- Chạy dưới `TestClient`: **có** cảnh báo.
- Chạy dưới `uvicorn` thật: **không** cảnh báo.

Kết luận: đó là artefact của event loop bị đóng đột ngột trong `TestClient`,
không phải lỗi production. Vì vậy repo giữ **hai** smoke test: một qua
`TestClient` (nhanh, tiện debug), một qua `uvicorn` thật (kiểm tra đúng
đường deployment).

> Bài học: trước khi “sửa” một cảnh báo, hãy cô lập xem nó do đâu. Rất dễ
> thêm code phức tạp để trị một thứ chỉ xuất hiện trong test harness.

## 2.6 Bằng chứng chạy thật (uvicorn)

```
ready: ready
=== turn 1: tool use ===
  init: model=high[1m] tools=27 slash=52
  tool_use: Read {"file_path": "D:\\agent-sdk\\workspace\\README.md"}
  tool_result: # Workspace cho agent …
  text: README.md cho biết đây là thư mục làm việc…
  result: turns=2 cost=$0.083
  event counts: {init:1, tool_use:1, tool_result:1, assistant_text:1, result:1}

=== turn 2: same session ===
  text: File vừa đọc tên là `README.md`…
  event counts: {assistant_text:1, result:1}
```

Ba điều được chứng minh:

1. `init` chỉ **một lần** (đã lọc bản lặp).
2. `tool_use` ↔ `tool_result` đến đúng cặp theo `tool_use_id`.
3. Lượt 2 nhớ lượt 1 trong **cùng process** (không resume từ đĩa).

## 2.7 Đọc `routes/chat.py` — WebSocket

```python
@router.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
    await websocket.accept()

    async def sink(event: ServerEvent) -> None:
        await websocket.send_json(event.model_dump())

    session = await manager.create(sink)
    try:
        while True:
            command = ClientCommand.model_validate(await websocket.receive_json())
            await session.send(command)
    except WebSocketDisconnect:
        pass
    finally:
        await manager.close(session.id)
```

Điểm cần thấy: **`sink` được tạo từ chính WebSocket này**. Mỗi kết nối =
một phiên = một CLI subprocess. Đóng tab = `manager.close()` = `disconnect()`
= CLI chết. (Phase 5 sẽ thêm nhánh `permission_response` đi thẳng tới broker.)

## 2.8 Vòng đời trạng thái

```
CONNECTING ──connect()──► READY ──user_message──► BUSY ──result──► READY
   (ws onopen)                                 └──error──► ERROR
```

`stop()` gửi một `interrupt` vào inbox để đánh thức `_pump` khỏi `inbox.get()`,
rồi `_pump` gọi `disconnect()` trong `finally`. Chi tiết nhỏ nhưng quan
trọng: nếu `_pump` đang bận trong `receive_response()`, `wait_for` sẽ chờ
tới 15s rồi cancel — để không bao giờ treo khi đóng tab giữa lượt.

## 2.9 Thử nghiệm

```bash
# nhanh (TestClient)
python tools/smoke_phase2.py

# sát thực tế (uvicorn + websockets client)
python tools/smoke_phase2_uvicorn.py
```

## 2.10 Câu hỏi tự kiểm tra

1. Vì sao `send()` không được gọi thẳng `client.query()`?
2. Nếu hai task cùng `receive_messages()`, triệu chứng sẽ trông thế nào?
3. `receive_response()` dựa vào message nào để biết hết lượt?
4. Tại sao cần lọc `init` lặp lại ở server chứ không ở UI?
5. Vì sao cảnh báo `unclosed transport` chỉ hiện dưới `TestClient`?

Sang [phase-3-ui.md](phase-3-ui.md).