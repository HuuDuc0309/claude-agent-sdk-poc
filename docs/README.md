# Tài liệu học — Claude Agent SDK POC

Bộ walkthrough này đi theo **đúng thứ tự commit** của repo. Mỗi phase một file,
đọc xong phase nào thì `git checkout <tag>` của phase đó để xem code tỉ mỉ.

| # | Phase | Tag | Đọc file | Bạn sẽ học |
|---|---|---|---|---|
| — | Tổng quan | — | [00-overview.md](00-overview.md) | SDK làm gì, tại sao kiến trúc lại như vậy |
| 0 | Khung repo | `phase-0-scaffold` | [phase-0-scaffold.md](phase-0-scaffold.md) | config, env, `/health`, cwd của agent |
| 1 | Gọi một lần | `phase-1-oneshot` | [phase-1-oneshot.md](phase-1-oneshot.md) | `query()`, lifecycle, 5 loại message |
| 2 | WebSocket | `phase-2-websocket` | [phase-2-websocket.md](phase-2-websocket.md) | `ClaudeSDKClient`, pump task, event mapping |
| 3 | Giao diện | `phase-3-ui` | [phase-3-ui.md](phase-3-ui.md) | reducer event → state, ghép tool_use/result |
| 4 | Slash command | `phase-4-slash` | [phase-4-slash.md](phase-4-slash.md) | `get_server_info()`, palette, `.claude/commands` |
| 5 | Human-in-the-loop | `phase-5-hitl` | [phase-5-hitl.md](phase-5-hitl.md) | `can_use_tool`, Future, khoá CLI chờ người |
| — | Wire protocol | — | [protocol.md](protocol.md) | Đặc tả từng event (tra cứu khi làm phase 6+) |

## Đọc nhanh trong 5 phút

```
Frontend (React)  ──ws──►  FastAPI route   ──►  ChatSession (1 client/phiên)
                                   │                    │
                                   │                    ▼
                                   │            ClaudeSDKClient   ──stdio──►  Claude Code CLI
                                   │                    │
                                   └──◄── ServerEvent ──┘  (to_events)
```

- **Phase 1** trả lời: *SDK trả những message gì?*
- **Phase 2** trả lời: *Làm sao giữ một phiên sống và stream nó ra ngoài?*
- **Phase 3** trả lời: *Làm sao biến event thành giao diện?*
- **Phase 4** trả lời: *Slash command lấy từ đâu và chạy thế nào?*
- **Phase 5** trả lời: *Làm sao chặn agent lại để con người quyết định?*

## Quy ước trong tài liệu

- **“Đọc gì”** — file + hàm nên mở khi đọc code.
- **“Vì sao”** — lý do thiết kế; phần này quan trọng hơn code.
- **“Cạm bẫy”** — lỗi mà *chính repo này đã gặp và đã sửa*, kèm cách phát hiện.
- **“Thử nghiệm”** — lệnh/câu prompt để tự tay kiểm chứng.

## Môi trường đã kiểm chứng

Tài liệu viết theo đúng phiên bản đã chạy thật trên máy dựng repo:

| Thành phần | Phiên bản |
|---|---|
| `claude-agent-sdk` (Python) | 0.2.189 |
| Claude Code CLI | 2.1.332 |
| Python | 3.12 |
| Node | 24 |
| FastAPI | 0.115+ |

Nếu bạn cài bản SDK khác, chạy `python tools/dump_api.py` để xem lại chữ ký
thật của bản mình đang dùng — **đừng tin trí nhớ, hãy tin package đã cài.**