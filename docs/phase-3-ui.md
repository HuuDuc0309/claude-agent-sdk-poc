# Phase 3 — Giao diện React TS

> **Tag:** `phase-3-ui`
> **Commit:** `phase 3: React TS chat UI (stream, thinking, tool card, markdown)`
> **Mục tiêu:** Biến các `ServerEvent` ở Phase 2 thành giao diện chat thật.

Về SDK, phase này **không thêm gì mới**. Giá trị của nó là chứng minh wire
protocol đủ để dựng một UI phức tạp, và chỉ ra những chỗ *dễ làm sai*.

## 3.1 File tạo ra

```
frontend/
  package.json, tsconfig.json, vite.config.ts, index.html
  src/
    main.tsx
    App.tsx
    types.ts                    ← wire protocol phía FE (khớp schemas.py)
    hooks/useChatSession.ts     ← bộ não: event → state
    components/
      Shell.tsx, StatusBar.tsx
      TurnView.tsx              ← hội thoại từng lượt
      Composer.tsx              ← ô nhập kiểu terminal
      Markdown.tsx              ← render markdown tối giản
    styles.css
```

## 3.2 Vì sao Vite proxy?

`vite.config.ts` proxy `/api` (cả `ws: true`) sang `:8000`. Nhờ vậy frontend
luôn dùng đường dẫn tương đối `/api/ws/chat`, không phải hard-code host,
và không vướng CORS lúc dev.

```ts
proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: true, ws: true } }
```

## 3.3 `useChatSession.ts` — bộ não của UI

Đây là file nên đọc kỹ nhất ở phase này. Nó là **reducer** từ event sang
state hiển thị.

### Trạng thái giữ

| State | Nghĩa |
|---|---|
| `status` | `connecting` / `ready` / `error` của WebSocket |
| `session` | `SessionInfo` (model, cwd, tools, slashCommands) |
| `turns` | mảng các lượt, mỗi lượt gồm `items: ChatItem[]` |
| `busy` | đang có lượt chạy |
| `thinkingTokens` | counter để hiện “đang nghĩ…” |

### Ref (không gây re-render)

| Ref | Vì sao là ref chứ không phải state |
|---|---|
| `wsRef` | kết nối socket, không phải dữ liệu render |
| `busyRef` | cần đọc giá trị mới nhất trong callback, tránh closure cũ |
| `activeTurn` | id lượt đang stream; event đến cần biết gắn vào đâu |

### Cơ chế “gắn vào lượt đang mở”

```ts
const patchActiveTurn = (fn: (turn: Turn) => Turn) => {
  const ref = activeTurn.current;
  if (!ref) return;
  setTurns((prev) => prev.map((t) => (t.id === ref.turnId ? fn(t) : t)));
};
```

Mọi `assistant_text`, `thinking`, `tool_use`... đều đi qua đây. Khi `result`
tới, `activeTurn.current = null` → event sau rơi vào khoảng không (đúng ý:
lượt đã xong).

## 3.4 Ba điều dễ làm sai

### (a) Ghép `tool_use` ↔ `tool_result` phải **theo id**

```ts
case "tool_result":
  items.map((item) =>
    item.kind === "tool" && item.id === event.data.tool_use_id
      ? { ...item, status: ..., result: ... }
      : item
  )
```

`tool_use` lưu `id = event.data.id` (= `tool_use_id` của SDK). `tool_result`
tìm lại đúng item đó. Đừng ghép theo *thứ tự*: một lượt có thể có nhiều tool
chạy **song song** và result trả về không theo thứ tự.

### (b) Text liền nhau phải gộp vào **một** item

```ts
function appendText(items, text) {
  const last = items[items.length - 1];
  if (last?.kind === "text") return [...items.slice(0,-1), { ...last, text: last.text + text }];
  return [...items, { id: nextId(), kind: "text", text }];
}
```

Model stream nhiều `TextBlock` liên tiếp. Nếu tạo mỗi block một bong bóng,
UI sẽ vỡ vụn. Gộp vào item text cuối → một đoạn liền mạch.

### (c) `busy` phải dùng ref trong callback

`sendMessage` được tạo bằng `useCallback([])`. Nếu nó đọc state `busy` trực
tiếp, closure sẽ thấy giá trị *cũ* và cho phép gửi chồng lượt. `busyRef`
luôn đọc giá trị hiện tại.

## 3.5 `TurnView.tsx` — cách một lượt được vẽ

```
<turn>
  user-bubble                      ← câu hỏi của người
  agent-block
    ├─ TextItem    → <Markdown>
    ├─ ThinkingItem→ <details> thu gọn
    ├─ ToolItem    → <ToolCard>    ← input + result, mở khi đang chạy
    ├─ streaming?  → "Agent đang làm việc…"
    └─ result      → "2 turn · 2.4s · $0.0840"
</turn>
```

`ToolCard` tự mở khi tool `running`, tự thu khi xong — để bạn thấy tiến độ
mà không phải bấm.

## 3.6 `Markdown.tsx` — vì sao tự viết

Ba lựa chọn: dùng `react-markdown`, dùng `dangerouslySetInnerHTML`, hoặc tự
viết. Repo chọn tự viết vì:

1. **Là repo học** — thấy rõ một renderer markdown gồm những gì.
2. **An toàn** — mọi thứ đi qua React text node (tự escape). Không có đường
   XSS từ output của model. Không dùng `dangerouslySetInnerHTML` ở đâu cả.
3. **Đủ dùng** — Claude Code chủ yếu in heading, list, code fence, inline
   code, bold, và **bảng** (như output của `/context`).

Nó hỗ trợ đúng chừng đó: code fence, heading, list, table, hr, và inline
`` `code` `` / `**bold**` / `*italic*` / `[link](url)`.

> Muốn render markdown đầy đủ (math, footnote, HTML nhúng)? Đổi sang
> `react-markdown` + `remark-gfm`. Ranh giới đã sạch: chỉ component này đổi.

## 3.7 `Composer.tsx` — UX kiểu terminal

| Phím | Hành vi |
|---|---|
| `Enter` | gửi |
| `Shift+Enter` | xuống dòng |
| `Esc` (khi busy) | interrupt |

Textarea tự giãn theo số dòng (`rows`). Khi busy, nút đổi thành **Stop** —
đây là chỗ dùng `interrupt()` của `ClaudeSDKClient`.

## 3.8 Bằng chứng chạy thật

Trình duyệt thật, prompt *“Đọc file README.md… tóm tắt 2 câu”*:

- Tool card `Read D:\agent-sdk\workspace\README.md` với status chấm xanh.
- Mở ra thấy **Input** (`{"file_path": …}`) và **Result** (nội dung có số dòng).
- Thinking thu gọn, text markdown, footer `2 turn · 2.4s · $0.0840`.

## 3.9 Thử nghiệm

```bash
# backend
cd backend && uvicorn app.main:app --port 8000
# frontend
cd frontend && npm install && npm run dev      # http://localhost:5173
```

Thử: một câu hỏi thường, một câu buộc dùng tool, và bấm Stop giữa chừng.

## 3.10 Câu hỏi tự kiểm tra

1. Vì sao `tool_result` phải ghép theo `tool_use_id` chứ không theo thứ tự?
2. Nếu `appendText` không gộp, UI sẽ trông thế nào khi model trả lời dài?
3. Tại sao `busy` phải có cả state (để render) **và** ref (để đọc trong
   callback)?
4. `Markdown.tsx` chống XSS bằng cách nào, và tại sao không cần sanitizer?

Sang [phase-4-slash.md](phase-4-slash.md).