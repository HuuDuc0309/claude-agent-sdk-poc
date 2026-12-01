# Phase 5 — Human-in-the-loop

> **Tag:** `phase-5-hitl`
> **Commit:** `phase 5: human-in-the-loop tool approval`
> **Mục tiêu:** Mọi tool **không** nằm trong `allowed_tools` phải dừng lại
> chờ con người bấm Cho phép / Từ chối — và CLI thật sự đứng yên trong lúc chờ.

Đây là phase thú vị nhất về mặt kiến trúc. Nó buộc phải đối diện với một
sự thật của Phase 2: **`_pump` bị chiếm trong suốt một lượt**.

## 5.1 `allowed_tools` là gì (nhắc lại)

Trong `config.py`, mặc định `Read,Glob,Grep,WebSearch,WebFetch,TodoWrite`.
Đó là “chạy luôn, không hỏi”. Mọi tool khác (`Write`, `Edit`, `Bash`,
`AskUserQuestion`…) sẽ **rơi vào callback `can_use_tool`**.

```python
ClaudeAgentOptions(
    permission_mode="default",          # cần; bypassPermissions sẽ bỏ qua callback
    allowed_tools=settings.allowed_tools,
    can_use_tool=self.permissions.can_use_tool,   # ← phase 5
)
```

> Điều kiện quan trọng: nếu để `permission_mode="bypassPermissions"` hoặc
> `acceptEdits`, callback sẽ **không** được gọi cho những tool bị mode đó
> tự duyệt. Muốn thấy thẻ duyệt, giữ `default`.

## 5.2 Cơ chế: callback chạy trong task riêng của SDK

Điểm cốt lõi (đã đọc trong source SDK 0.2.189):

- CLI gửi một *control request* `can_use_tool` qua stdio.
- SDK xử lý control request trong **một task riêng** (`_handle_control_request`
  được gọi bằng `spawn_task`), **không** phải trong task mà bạn đang
  `async for` message.
- Vì vậy callback có thể `await` một `Future` **vô thời hạn** mà **không**
  chặn việc đọc message. UI vẫn nhận được text/thinking đã stream trong lúc
  chờ duyệt.

Trong khi đó, **chính CLI** đứng yên: nó chưa chạy tool, nó chờ phản hồi
control request. Đó là “human-in-the-loop” thật, không phải giả lập ở UI.

## 5.3 Đọc code — `sdk/permissions.py`

### `can_use_tool(tool_name, tool_input, context) -> PermissionResult`

```python
request_id = context.tool_use_id or uuid.uuid4().hex   # id để UI tham chiếu
future = asyncio.get_running_loop().create_future()     # ← sẽ được resolve từ WS
self._pending[request_id] = PendingApproval(...)

await self._emit("permission_request", {
    "request_id": request_id, "tool_name": tool_name, "tool_input": tool_input,
    "title": context.title, "description": context.description,
    "blocked_path": context.blocked_path, "agent_id": context.agent_id,
})

try:
    result = await asyncio.wait_for(future, timeout=self._timeout)   # 300s
except asyncio.TimeoutError:
    result = PermissionResultDeny(message="…quá thời gian…")
finally:
    self._pending.pop(request_id, None)

await self._emit("permission_resolved", {"request_id": request_id, "behavior": result.behavior})
return result
```

Điểm cần thấy:

1. **`Future` là cầu nối.** Một đầu là callback (task của SDK), đầu kia là
   vòng đọc WebSocket.
2. **`asyncio.wait_for` = an toàn.** Không bao giờ treo CLI vĩnh viễn vì
   người dùng đóng tab. Hết `AGENT_PERMISSION_TIMEOUT` → tự deny.
3. **`finally: pop`.** Không rò rỉ request trong bộ nhớ.

### `resolve(request_id, behavior, message)`

Được gọi từ **vòng đọc WebSocket**, không qua inbox:

```python
if behavior == "allow":
    pending.future.set_result(PermissionResultAllow(updated_input=pending.tool_input))
else:
    pending.future.set_result(PermissionResultDeny(message=...))
```

`PermissionResultAllow.updated_input` là cửa để **sửa** input trước khi chạy
(ví dụ thêm `timeout 10` vào lệnh Bash). Repo giữ nguyên input — đây là bài
tập mở rộng rất tốt.

## 5.4 Cái bẫy lớn nhất — và cách repo đã thoát

### Nếu để `permission_response` đi qua inbox của session

Thứ tự thời gian khi UI bấm Allow:

```
_pump: await client.receive_response()   ← đang CHỜ, chưa thể đọc inbox
  ...
  callback can_use_tool: await future     ← đang chờ resolve
  ...
WS loop: gửi permission_response vào inbox ─► _pump KHÔNG đọc inbox lúc này
                                               → future không bao giờ resolve
                                               → CLI treo tới timeout
```

Đây là **deadlock** kinh điển: `_pump` không thể `await receive_response()`
và `await inbox.get()` cùng lúc.

### Cách sửa trong `routes/chat.py`

```python
while True:
    command = ClientCommand.model_validate(await websocket.receive_json())

    if command.type == "permission_response":        # ← đi THẲNG tới broker
        session.permissions.resolve(command.request_id, command.behavior, command.message)
        continue

    await session.send(command)                      # còn lại: vào inbox
```

> Nguyên tắc đọc lại được: **inbox chỉ dành cho lệnh cần `_pump` rảnh.**
> Bất cứ thao tác nào phải xảy ra *trong khi* `_pump` đang bận thì không được
> đi qua inbox. `permission_response` là loại thứ nhất; `interrupt` thì vẫn
> đi qua inbox vì nó chờ `_pump` rảnh.

## 5.5 UI — `PermissionCard.tsx`

Thứ tự hiển thị có chủ đích:

1. **Tên tool** + chấm màu (đỏ nếu risky: Bash/Write/Edit/NotebookEdit).
2. **`description`** từ CLI (nếu có).
3. **Lệnh hoặc input**: nếu `tool_input.command` thì in thô lệnh; ngược lại
   in JSON.
4. **Nút Allow / Deny** + ô “lý do từ chối” (model sẽ đọc lý do này).

Khi bấm, UI **lập tức** đổi card thành `resolved` (optimistic) rồi gửi
`permission_response`. Event `permission_resolved` từ backend xác nhận lại.

Trong lúc còn yêu cầu chưa duyệt, **composer bị khoá** và đổi placeholder
thành *“Đang chờ duyệt tool ở trên…”* — tránh người dùng gõ chồng.

Nhiều yêu cầu cùng lúc → chỉ hiện cái đầu, card ghi `+N đang chờ`.

## 5.6 `deny_all` khi đóng phiên

Nếu tab đóng lúc đang chờ duyệt, `manager.close()` gọi
`permissions.deny_all("Phiên đã đóng.")` để không còn `Future` nào treo lại
giữ callback trong bộ nhớ. Nhỏ nhưng cần thiết để không rò rỉ.

## 5.7 Bằng chứng chạy thật

`tools/smoke_phase5.py` — bật uvicorn với `AGENT_ALLOWED_TOOLS=Read,Glob,Grep`
(Write phải duyệt), chạy 2 lượt:

```
=== lượt 1 — DENY ===
  permission_request: Write {"file_path": "…hitl-test.txt", "content": "hello"}
  permission_resolved: deny
  tool_result: Từ chối theo yêu cầu người dùng     ← model ĐỌC được lý do
  file tồn tại sau deny: False                     ← file KHÔNG được tạo ✓

=== lượt 2 — ALLOW ===
  permission_request: Write {...}
  permission_resolved: allow
  tool_result: File created successfully at: …hitl-test.txt
  file tồn tại sau allow: True                     ← file ĐƯỢC tạo ✓
```

Trong trình duyệt thật: prompt *“Tạo file demo.md…”* → thẻ **CẦN DUYỆT**
hiện input JSON của `Write`; bấm **Cho phép** → tool chạy, card thu lại thành
`✓ Đã cho phép`, agent trả lời tiếp. Kiểm tra disk: `workspace/demo.md` có
nội dung.

Hai chi tiết tinh tế được thấy trong lượt allow:
- Agent còn tự gọi `PowerShell` để verify file — và **đó cũng bị duyệt**
  (một lượt có thể có nhiều yêu cầu duyệt).
- Nó còn gọi `AskUserQuestion` — cũng đi qua `can_use_tool`.

## 5.8 Ghi chú bảo mật

`allowed_tools` + `can_use_tool` là **điều khiển luồng**, không phải sandbox
tuyệt đối. Agent vẫn chạy trong process của bạn với quyền của bạn. Trước khi
dùng với dữ liệu thật:

- Tách `workdir` riêng (repo đã làm).
- Cân nhắc `sandbox=SandboxSettings(...)` của SDK, hoặc container.
- Không expose WebSocket ra ngoài khi chưa có auth.
- Luôn đặt `AGENT_PERMISSION_TIMEOUT` hợp lý.

## 5.9 Bài tập mở rộng (rất đáng làm)

1. **Sửa input khi duyệt**: cho phép người dùng chèn `timeout 10` vào lệnh
   Bash bằng `PermissionResultAllow(updated_input=...)`.
2. **Nhớ lựa chọn**: “cho phép loại tool này cả phiên” — lưu vào một set
   trong broker, tự `allow` các lần sau.
3. **Deny kèm `interrupt=True`**: từ chối và dừng luôn cả lượt.

## 5.10 Câu hỏi tự kiểm tra

1. Vì sao callback `can_use_tool` không chặn việc đọc message?
2. Vì sao `permission_response` **không** được đi qua inbox của `_pump`?
   (Vẽ timeline ra giấy để thấy deadlock.)
3. `PermissionResultAllow.updated_input` dùng để làm gì?
4. Điều gì xảy ra nếu người dùng đóng tab lúc đang chờ duyệt?
5. Vì sao `permission_mode="bypassPermissions"` làm callback không được gọi?

Tiếp theo: [protocol.md](protocol.md) để tra cứu event khi làm Phase 6+.