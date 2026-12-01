# Phase 1 — Gọi SDK một lần: `query()`

> **Tag:** `phase-1-oneshot`
> **Commit:** `phase 1: one-shot chat via query() over HTTP`
> **Mục tiêu:** Gọi Claude Code thật lần đầu, và **nhìn thẳng vào nguyên liệu
> thô** SDK trả về. Chưa có UI, chưa có WebSocket — chỉ một endpoint HTTP.

## 1.1 File tạo ra

```
backend/app/routes/chat.py   ← endpoint POST /api/chat
backend/app/schemas.py       ← ChatRequest / ChatResponse
tools/smoke_phase1.py        ← script kiểm chứng
```

`main.py` thêm `app.include_router(chat_router)`.

## 1.2 Toàn cảnh

```
POST /api/chat  ──►  query()  ──spawn──►  claude (process)  ──►  Anthropic API
                        │
                   yield message……
                        │
   SystemMessage ──► ghi model/tools/slash_commands
   AssistantMessage ──► content block: text / thinking / tool_use
   UserMessage ──► ToolResultBlock           (kết quả tool)
   ResultMessage ──► hết lượt: cost, turns, session_id
```

## 1.3 Đọc code — `routes/chat.py`

### (a) `query()` là async iterator, và **kết thúc** ở `ResultMessage`

```python
async for msg in query(prompt=req.prompt, options=_options(req.session_id)):
    ...
```

Không có `while True`. Vòng lặp tự dừng khi SDK đẩy ra `ResultMessage` rồi
đóng process. Đây là khác biệt cốt lõi với `ClaudeSDKClient` (Phase 2).

### (b) Options quyết định *mọi thứ* về hành vi agent

```python
ClaudeAgentOptions(
    cwd=settings.workdir,            # agent chỉ thấy thư mục này
    model=settings.model,            # None = để CLI tự quyết
    permission_mode=settings.permission_mode,
    allowed_tools=settings.allowed_tools,
    resume=session_id,               # None lần đầu; id các lần sau
    setting_sources=["project"],     # nạp .claude/ đó
)
```

`setting_sources=["project"]` là chi tiết bạn **bắt buộc** phải có để sau
này slash command và `CLAUDE.md` được nạp. Không có nó, agent vẫn chạy
nhưng “mù” với cấu hình của thư mục làm việc.

### (c) Bốn loại message — và điều bất ngờ về `UserMessage`

```python
if isinstance(msg, SystemMessage) and msg.subtype == "init":
    ...
elif isinstance(msg, AssistantMessage):
    for block in msg.content: ...       # text / thinking / tool_use
elif isinstance(msg, UserMessage):
    for block in msg.content: ...       # ToolResultBlock ← kết quả tool ở ĐÂY
elif isinstance(msg, ResultMessage):
    ...
```

Điều làm nhiều người mới bối rối: **kết quả tool không nằm trong
`AssistantMessage`.** Model *gọi* tool (AssistantMessage + ToolUseBlock),
CLI *chạy* tool, rồi đẩy kết quả lại dưới dạng `UserMessage` chứa
`ToolResultBlock`. Bạn ghép hai bên bằng `tool_use_id`.

## 1.4 Vì sao dùng `resume=` để multi-turn

`query()` spawn **process mới mỗi lần**. Process chết là mất context trong
RAM. Thứ còn lại là **session transcript ghi trên đĩa** (`~/.claude/projects/…`).
`resume=<id>` bảo CLI nạp lại transcript đó vào process mới.

```
lần 1: query(prompt="2+2?")              → session_id = S
lần 2: query(prompt="nhân đôi", resume=S) → process mới, có lịch sử của S
```

Đó là lý do endpoint nhận `session_id` do client gửi lại. (Phase 7 sẽ làm
việc này “tử tế” hơn với `ClaudeSDKClient` + UI quản lý phiên.)

## 1.5 Bằng chứng chạy thật

`tools/smoke_phase1.py` gọi thẳng hàm `chat()` (không cần HTTP server):

```
--- prompt: '2+2 bằng mấy?' ---
session_id     : d1f61c0a-…
model          : high[1m]
tools (count)  : 31
slash (count)  : 52 -> ['deep-research', 'design', ...]
num_turns      : 1
is_error       : False
content        : [('text', '4')]

--- lần 2: resume cùng session ---
session_id same: True
content        : [('thinking', 'Previous answer was 4, so doubled is 8.'), ('text', '8')]
```

Hai điều học được ngay:

1. **Lượt 2 nhớ lượt 1** (trả lời `8`, không phải hỏi lại `4` là gì).
2. Lượt 2 có `ThinkingBlock`; lượt 1 không có. Không có gì đảm bảo model
   luôn nghĩ — UI phải chịu được cả hai trường hợp.

## 1.6 Cạm bẫy đã gặp

### Lỗi model không tồn tại

```
ResultError: There's an issue with the selected model (claude-opus-5-5).
It may not exist or you may not have access to it.
```

Nguyên nhân: máy đang dùng gateway (`ANTHROPIC_BASE_URL`), gateway không có
tên model gốc. Cách sửa trong repo: cho `AGENT_MODEL` để trống được, khi đó
SDK không truyền `--model` và CLI dùng `ANTHROPIC_MODEL`.

> Bài học tổng quát: khi SDK báo lỗi, **đọc message gốc của CLI**, đừng chỉ
> đọc traceback Python. Ở đây CLI đã nói rất rõ.

## 1.7 Hạn chế (để thấy tại sao cần Phase 2)

| Vấn đề | Hệ quả |
|---|---|
| Không stream | Phải chờ cả lượt xong mới có JSON |
| Client không thấy tiến độ | Không có “đang gõ…”, không thấy tool đang chạy |
| Không interrupt được | Không có handle để dừng |
| Không duyệt được tool | Không có chỗ chen vào giữa tool_use và tool chạy |
| Multi-turn chỉ qua đĩa | Chậm, và mỗi lượt là một process mới |

## 1.8 Thử nghiệm

```bash
# script (không cần server)
python tools/smoke_phase1.py

# hoặc qua HTTP
uvicorn app.main:app --port 8000
curl -X POST http://127.0.0.1:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Liệt kê 3 file đầu tiên bằng tool Glob"}'
```

## 1.9 Câu hỏi tự kiểm tra

1. Message cuối cùng của một lượt `query()` **luôn** là gì?
2. Kết quả của tool `Read` đến ở message loại nào?
3. `setting_sources` bỏ trống thì mất gì? *(Gợi ý: `.claude/commands`,
   `CLAUDE.md`, và mọi cấu hình project.)*
4. Vì sao `resume=` lại bắt buộc nếu muốn nhiều lượt với `query()`?

Sang [phase-2-websocket.md](phase-2-websocket.md).