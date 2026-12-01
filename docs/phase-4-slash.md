# Phase 4 — Slash commands

> **Tag:** `phase-4-slash`
> **Commit:** `phase 4: slash commands (palette + discovery)`
> **Mục tiêu:** Liệt kê được mọi slash command Claude Code đang có, hiện
> palette gợi ý, và chạy chúng qua chat.

## 4.1 Hai nguồn thông tin — và tại sao chọn cái thứ hai

### Nguồn A: `SystemMessage(init).data["slash_commands"]`

Chỉ là **mảng tên**: `["deep-research", "design", "/help", ...]`. Đủ để biết
có gì, **không** đủ để dựng palette tử tế.

### Nguồn B: `await client.get_server_info()`  ← repo dùng cái này

Gọi được **ngay sau `connect()`**, trước lượt đầu tiên. Trả về nhiều hơn:

```json
{
  "commands": [
    { "name": "code-review",
      "description": "Review the current diff, or a PR number/branch/path target…",
      "argumentHint": "[low|medium|high|xhigh|max] [--fix] [--comment] …",
      "builtin": true },
    { "name": "design", "description": "Grant or revoke…", "argumentHint": "consent | revoke", "builtin": true }
  ],
  "output_style": "default",
  "claude_code_version": "2.1.332",
  "current_permission_mode": "default",
  "models": […], "account": {…}, "capabilities": […]
}
```

Có **mô tả + argumentHint** → palette mới hữu ích. Và vì có sẵn ở `connect()`,
UI biết danh sách lệnh **trước khi người dùng gõ câu đầu**.

## 4.2 Đọc code — `session.py::_server_info`

```python
async def start(self) -> None:
    self._client = ClaudeSDKClient(options=self._options())
    await self._client.connect()
    self._pump_task = asyncio.create_task(self._pump(), …)
    await self._emit("ready", await self._server_info())   # ← gửi kèm danh sách lệnh
```

`_server_info()` gom dữ liệu từ CLI thành shape UI cần, và có nhánh lỗi:
nếu `get_server_info()` fail thì phiên **vẫn chạy**, chỉ thiếu palette.

```python
return {
  "model": settings.model or info.get("model"),
  "cwd": str(settings.workdir),
  "permission_mode": info.get("current_permission_mode", settings.permission_mode),
  "tools": settings.allowed_tools,          # tool TỰ CHẠY, không phải toàn bộ
  "slash_commands": info.get("commands", []),
  "output_style": info.get("output_style"),
  "claude_code_version": info.get("claude_code_version"),
}
```

> Lưu ý `tools`: đây là danh sách **auto-allow** (xem Phase 0), không phải
> toàn bộ tool khả dụng. Init message mới có danh sách đầy đủ (`31 tools`).
> Nếu thấy số lệch nhau giữa status bar và log — đó là lý do, không phải bug.

## 4.3 Chạy slash command = gửi một prompt bình thường

Không có API riêng. Muốn chạy `/context` thì gửi đúng chuỗi `"/context"`:

```ts
send({ type: "user_message", text: "/context" })
```

Backend gọi `client.query("/context")`, CLI nhận ra đó là slash command và
xử lý. Kết quả quay về như một lượt thường (thường là một khối text markdown
lớn, như bảng `Context Usage`).

## 4.4 `.claude/commands/*.md` — command tự định nghĩa

Muốn thêm lệnh riêng, tạo file markdown trong `workspace/.claude/commands/`:

```
workspace/.claude/commands/summarize.md
```

Nội dung file chính là prompt (có thể dùng `$ARGUMENTS`). Điều kiện để CLI
thấy nó: `setting_sources` phải chứa `"project"` (Phase 1 đã đặt). Sau đó
`get_server_info()` sẽ trả thêm command với `"builtin": false`.

> Đây là đường mở rộng đúng đắn: thêm năng lực cho agent qua file, không
> phải sửa code backend.

## 4.5 Palette — `Composer.tsx`

```ts
// chỉ kích hoạt khi đang gõ đúng một token bắt đầu bằng "/"
const query = /^\/([^\s]*)$/.exec(text)?.[1].toLowerCase() ?? null;
```

Lọc theo tên **và** mô tả, nhưng **xếp hạng**:

| Hạng | Điều kiện |
|---|---|
| 0 | tên bắt đầu bằng query |
| 1 | tên chứa query |
| 2 | mô tả chứa query |

Tối đa 8 gợi ý.

### Hai lỗi UX đã gặp và đã sửa

#### Lỗi 1: `Enter` chấp nhận gợi ý thay vì gửi

Gõ `/context` (tên đầy đủ) rồi Enter → palette bắt mất, chỉ điền lại
`/context` chứ không gửi. Sửa:

```ts
const exactMatch = suggestions[active]?.name.toLowerCase() === query;
const paletteInterceptsEnter = paletteOpen && !exactMatch;
```

Khi đã gõ **đúng tên đầy đủ**, Enter phải **gửi**.

#### Lỗi 2: `/rev` chọn nhầm `/design`

Vì lọc cả mô tả, `/rev` khớp `/design` (mô tả có chữ *“revoke”*). Không có
xếp hạng thì mục khớp-mô-tả lọt lên đầu. Sửa bằng `rank()` ở trên → giờ
`/rev` cho ra `/code-review`, `/security-review` trước.

> Bài học UX: gợi ý dựa trên mô tả rất hữu ích (tìm theo ý nghĩa), nhưng
> **luôn** phải xếp khớp-đầu-tên lên trên, nếu không người dùng bị “cướp”
> đúng lúc họ gõ đúng tên.

## 4.6 Bằng chứng chạy thật

- Gõ `/` → palette hiện 52 lệnh, có mô tả và argumentHint.
- Gõ `/rev` → `/code-review`, `/security-review` lên đầu.
- Gửi `/context` → nhận về bảng `Context Usage` render bằng `Markdown.tsx`
  thành **bảng thật** (Category / Tokens / Percentage), không phải text thô.

## 4.7 Ghi chú: vì sao phải sửa `Markdown.tsx` sau phase này

Output của `/context` là markdown có **bảng**. Ban đầu renderer chưa có case
`table` → hiện ra `| Category | Tokens |` thô. Phase 4 thêm nhánh bảng. Đây
là ví dụ điển hình của vòng lặp “chạy thật → thấy thiếu → bổ sung”.

## 4.8 Thử nghiệm

```bash
# chạy app rồi thử trong UI:
/            # xem palette
/rev         # xem xếp hạng
/context     # xem bảng render
/help        # danh sách lệnh của CLI
```

Thêm command riêng:

```bash
mkdir workspace/.claude/commands
cat > workspace/.claude/commands/tomtat.md <<'EOF'
Tóm tắt thư mục hiện tại trong 5 gạch đầu dòng. Chỉ dùng tool Read/Glob.
EOF
# reload trang -> gõ /tomtat
```

## 4.9 Câu hỏi tự kiểm tra

1. Vì sao `get_server_info()` tốt hơn `init.slash_commands`?
2. Làm sao chạy `/compact` từ UI? *(Gửi chuỗi `"/compact"` như prompt.)*
3. Điều kiện để `.claude/commands/*.md` được nạp?
4. Vì sao palette phải xếp hạng khớp-đầu-tên lên trước?

Sang [phase-5-hitl.md](phase-5-hitl.md).