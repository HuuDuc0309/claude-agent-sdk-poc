# Lộ trình học theo phase

Mỗi phase = 1 commit + 1 tag. Code mỗi phase đủ nhỏ để đọc trong một lần ngồi.

| # | Tag | Mục tiêu | File chính | Học được |
|---|---|---|---|---|
| 0 | `phase-0-scaffold` | Khung repo, config, `/health` | `backend/app/config.py`, `main.py` | Cấu trúc, env |
| 1 | `phase-1-oneshot` | Gọi `query()` một lần qua HTTP | `routes/chat.py` | lifecycle của `query()`, các loại message |
| 2 | `phase-2-websocket` | `ClaudeSDKClient` sống lâu + WebSocket | `sdk/session.py`, `manager.py`, `events.py` | streaming mode, pump task, event mapping |
| 3 | `phase-3-ui` | React TS UI: chat, thinking, tool card | `frontend/src/**` | reducer + wire protocol |
| 4 | `phase-4-slash` | Slash commands | `events.py` (init), `CommandPalette.tsx` | init payload `slash_commands`, `.claude/commands` |
| 5 | `phase-5-hitl` | Duyệt tool trước khi chạy | `sdk/permissions.py`, `PermissionCard.tsx` | `can_use_tool`, Future ↔ UI |
| 6 | `phase-6-hooks` | Audit hooks, timeline, cost | `sdk/hooks.py`, `ToolTimeline.tsx` | `PreToolUse` / `PostToolUse` / `Stop` |
| 7 | `phase-7-resume` | Lưu & resume session | `manager.py`, `Sidebar.tsx` | `resume=`, `list_sessions()` |
| 8 | `phase-8-stream` | Token streaming + interrupt + mode | `session.py`, `Composer.tsx` | `include_partial_messages`, `StreamEvent` |

## Cách đi

```bash
git tag                       # xem danh sách phase
git show phase-2-websocket    # xem đúng phần thay đổi của phase đó
git checkout phase-2-websocket
```

Mỗi phase có mục "Đọc gì" trong commit message và trong file tương ứng.

## Câu hỏi tự kiểm tra

- **P1**: `query()` kết thúc khi nào? Message cuối cùng luôn là gì?
- **P2**: Vì sao chỉ có *một* task được gọi `receive_messages()`? Nếu 2 task cùng đọc thì sao?
- **P3**: `tool_use` và `tool_result` ghép cặp bằng field nào?
- **P4**: Slash command lấy từ đâu, và gửi nó đi bằng cách nào?
- **P5**: `can_use_tool` chạy ở task nào? Tại sao chờ `Future` không làm nghẽn stream?
- **P6**: Hook trả về `{}` nghĩa là gì? `PreToolUse` block tool bằng cách nào?
- **P7**: `session_id` nào để resume — id của backend hay id của Claude Code?
- **P8**: `StreamEvent.event` có dạng gì, và vì sao vẫn cần message đầy đủ?