# Claude Agent SDK POC — Chat UI cho Claude Code

Repo học tập: xây một **giao diện chat trực tiếp với Claude Code** (giống chat trong terminal),
có **slash commands**, **human-in-the-loop** (duyệt tool trước khi chạy), và **streaming** theo thời gian thực.

```
┌──────────────────┐   WebSocket   ┌──────────────────┐   stdio/JSON   ┌────────────────┐
│  React + TS UI   │ ◄───────────► │  FastAPI backend │ ◄────────────► │  Claude Code   │
│  (chat, palette) │   JSON events │  ClaudeSDKClient │   control      │  CLI (Agent    │
└──────────────────┘               └──────────────────┘   protocol     │  SDK runtime)  │
                                                                        └────────────────┘
```

> **Đây là công cụ dev chạy local.** Backend chạy Claude Code CLI trên máy bạn với quyền của bạn.
> Không expose ra Internet khi chưa thêm auth + sandbox.

## Yêu cầu

| Thành phần | Phiên bản đã kiểm tra | Ghi chú |
|---|---|---|
| Python | 3.12 | SDK cần 3.10+ |
| Node.js | 24 | cho frontend và Claude Code CLI |
| Claude Code CLI | 2.1.300 | SDK gọi CLI qua subprocess (`claude` phải có trong PATH) |
| `claude-agent-sdk` | 0.2.189 | cài bằng pip |

Claude Code CLI phải đăng nhập sẵn (`claude` chạy được trong terminal), hoặc set `ANTHROPIC_API_KEY`.

## Quickstart

```bash
# 1. Backend
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                  # macOS/Linux: cp .env.example .env
python run.py                           # ← dùng run.py, KHÔNG dùng --reload trên Windows

# 2. Frontend (terminal khác)
cd frontend
npm install
npm run dev
```

Mở http://localhost:5173

> **Windows:** không chạy `uvicorn --reload`. Cờ đó buộc uvicorn dùng
> `SelectorEventLoop`, mà loop này **không spawn được subprocess** → SDK báo
> `NotImplementedError` khi mở chat. `python run.py` đặt đúng
> `ProactorEventLoop` và hỗ trợ `--port=`.
> Linux/macOS thì `uvicorn app.main:app --reload` bình thường.

## Học theo phase

Mỗi phase là **một commit riêng** trên nhánh `main`, code tăng dần từ ít đến nhiều.
👉 **Bắt đầu đọc tại [docs/README.md](docs/README.md)** — mỗi phase có một
walkthrough chi tiết (đọc file nào, vì sao, cạm bẫy đã gặp, câu hỏi tự kiểm tra).

```bash
git tag                    # danh sách phase
git show phase-2-websocket # đúng phần thay đổi của phase đó
git checkout phase-3-ui    # nhảy tới phase 3
```

| Phase | Tag | Nội dung |
|---|---|---|
| — | — | [Tổng quan](docs/00-overview.md) · [Wire protocol](docs/protocol.md) |
| 0 | `phase-0-scaffold` | Config, `/health`, workspace |
| 1 | `phase-1-oneshot` | `query()` một lần |
| 2 | `phase-2-websocket` | `ClaudeSDKClient` + WebSocket |
| 3 | `phase-3-ui` | React TS chat UI |
| 4 | `phase-4-slash` | Slash commands |
| 5 | `phase-5-hitl` | Human-in-the-loop |

Phase 6–8 (hooks, resume session, token streaming) đang được xây tiếp — xem
[PHASES.md](PHASES.md) cho kế hoạch.

## Cấu trúc

```
backend/app/
  config.py          # đọc env, workspace, model
  schemas.py         # wire protocol (pydantic)
  sdk/events.py      # SDK message  →  wire event
  sdk/session.py     # 1 session = 1 ClaudeSDKClient + queue + pump
  sdk/manager.py     # vòng đời nhiều session
  sdk/permissions.py # can_use_tool  (phase 5)
  sdk/hooks.py       # hooks audit     (phase 6)
  routes/chat.py     # WebSocket
  main.py            # FastAPI app
frontend/src/
  hooks/useChatSession.ts   # state machine của UI
  components/               # ChatView, Composer, ToolCard, ...
workspace/            # thư mục agent được phép thao tác (cwd của CLI)
docs/                 # kiến trúc + wire protocol
```

## Biến môi trường (backend/.env)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Bỏ trống nếu CLI đã login |
| `AGENT_MODEL` | `claude-opus-5-5` | Model cho Claude Code |
| `AGENT_PERMISSION_MODE` | `default` | `default` bật hỏi duyệt; `acceptEdits`, `plan`, `bypassPermissions` |
| `AGENT_WORKDIR` | `<repo>/workspace` | cwd cho agent (nơi nó đọc/ghi file) |
| `AGENT_ALLOWED_TOOLS` | danh sách đọc-only | Tool tự chạy không hỏi |
| `AGENT_PERMISSION_TIMEOUT` | `300` | giây chờ người dùng duyệt trước khi auto-deny |