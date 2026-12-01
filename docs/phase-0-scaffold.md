# Phase 0 — Khung repo

> **Tag:** `phase-0-scaffold`
> **Commit:** `phase 0: scaffold (config, FastAPI /health, workspace)`
> **Mục tiêu:** Dựng xương sống trước khi đụng tới SDK. Xong phase này chạy
> `curl /health` là có JSON trả về.

## 0.1 Cấu trúc tạo ra ở phase này

```
backend/
  requirements.txt
  .env.example
  app/
    __init__.py
    config.py      ← toàn bộ cấu hình đọc từ env
    main.py        ← FastAPI app + /health
workspace/
  README.md        ← cwd của agent (agent chỉ thấy thư mục này)
.gitignore
```

Frontend chưa có. Phase 0 cố tình **chỉ backend** để bạn thấy rõ nhất một
điều: SDK không liên quan gì tới web framework. FastAPI chỉ là nơi *expose*
một phiên chat ra ngoài.

## 0.2 `config.py` — đọc gì, vì sao

Mở `backend/app/config.py`. Có ba quyết định đáng chú ý:

### (1) Dùng class thường + `os.getenv`, không dùng `BaseSettings`

```python
class Settings:
    model: str | None = os.getenv("AGENT_MODEL") or None
settings = Settings()
```

Với mục đích học, một class đọc env lúc import là đủ và **dễ đọc hơn**
`pydantic-settings`. Nếu cần validate kiểu, reload khi file `.env` đổi…
thì chuyển sang `BaseSettings`; repo này không cần.

### (2) `model` cho phép `None`

```python
model: str | None = os.getenv("AGENT_MODEL") or None
```

Để trống → `None` → SDK **không truyền** `--model`, CLI dùng
`ANTHROPIC_MODEL` của môi trường. Quyết định này đến từ một lỗi thật:
máy dựng repo dùng gateway riêng (`ANTHROPIC_BASE_URL`), nên
`claude-opus-5-5` bị từ chối với lỗi *“model may not exist or you may not
have access”*. Để cho env quyết định thì code chạy được ở cả hai nơi.

### (3) `allowed_tools` mặc định là **read-only**

```python
allowed_tools: list[str] = _split_csv(
    os.getenv("AGENT_ALLOWED_TOOLS", "Read,Glob,Grep,WebSearch,WebFetch,TodoWrite")
)
```

Đây là tiền đề cho Phase 5. Các tool **không** nằm trong danh sách (Write,
Edit, Bash) sẽ phải đi qua bước duyệt của con người. Mặc định an toàn ngay
từ đầu là một thói quen tốt khi làm việc với agent có quyền ghi.

### (4) `workdir` là “thế giới” của agent

```python
workdir: Path = Path(os.getenv("AGENT_WORKDIR") or (REPO_ROOT / "workspace")).resolve()
```

`workdir` này chính là `cwd` truyền cho `ClaudeAgentOptions`. Agent **chỉ
đọc/ghi trong đây**. Đây là ranh giới an toàn thô (sandboxing thật sự chặt
hơn cần `sandbox=` của SDK hoặc container; xem ghi chú cuối Phase 5).

## 0.3 `main.py` — app tối thiểu

```python
app = FastAPI(title=settings.app_name)
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin], ...)

@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "model": ..., "workdir": ..., "allowed_tools": ...}
```

Vì sao có `/health` ngay từ đầu? Vì nó trả về **chính những giá trị config
mà agent sẽ dùng**. Khi gặp sự cố ở phase sau, câu hỏi đầu tiên bao giờ
cũng là: *“backend có đang đọc đúng model/tools/workdir không?”* — và
`/health` trả lời ngay.

> Thực tế trong quá trình dựng repo: `AGENT_MODEL` bị đặt sai (tên model
> của gateway) và `/health` là chỗ phát hiện ra đầu tiên.
> Câu trả lời trông như:
> `{"model":"high[1m]","permission_mode":"default","workdir":"D:\\agent-sdk\\workspace","allowed_tools":["Read","Glob","Grep"]}`

## 0.4 `workspace/` — vì sao tách riêng

Agent được quyền `Write`/`Edit`/`Bash`. Nếu `cwd` là thư mục repo, agent có
thể sửa chính code của bạn khi bạn đang thử. Tách `workspace/` ra:

- Bạn thử `Edit`, `Write`, `Bash` thoải mái mà không sợ hỏng repo.
- Dễ `rm -rf workspace/*` để reset khi file rác đầy lên.
- `workspace/README.md` vừa là dữ liệu để agent đọc thử, vừa là hướng dẫn
  cho chính người đọc repo.

## 0.5 Thử nghiệm

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env      # cp trên macOS/Linux
python run.py               # Windows: KHÔNG dùng uvicorn --reload (xem dưới)
```

Mở một terminal khác:

```bash
curl http://127.0.0.1:8000/health
```

Kỳ vọng: JSON có `status: "ok"`, đúng `workdir`, đúng `allowed_tools`.

### Cạm bẫy Windows: `--reload` phá SDK

Triệu chứng: mở chat là `NotImplementedError` ở
`asyncio/base_events.py::_make_subprocess_transport`, kèm SDK không tìm thấy
Claude Code.

Nguyên nhân (đọc `uvicorn/config.py`):

```python
@property
def use_subprocess(self) -> bool:
    return bool(self.reload or self.workers > 1)
```

Có `--reload` → uvicorn chọn `SelectorEventLoop` trên Windows; loop này
**không hỗ trợ subprocess**, mà Agent SDK spawn CLI bằng subprocess.

Cách sửa: `python run.py` — file này đặt `WindowsProactorEventLoopPolicy()`
và cảnh báo nếu bạn cố dùng `--reload`. Linux/macOS không bị.

## 0.6 Câu hỏi tự kiểm tra

1. Nếu bỏ trống `AGENT_MODEL` trong `.env` thì Claude Code dùng model nào?
   *(Gợi ý: `ANTHROPIC_MODEL` của môi trường, hoặc model mặc định của CLI.)*
2. Vì sao `workdir` mặc định là `workspace/` chứ không phải gốc repo?
3. `allowed_tools` là “danh sách tool được phép chạy”, hay “danh sách tool
   tự chạy không hỏi”? *(Đáp án: cái sau — Phase 5 sẽ lợi dụng điều này.)*

## 0.7 Sang phase 1

Phase 1 sẽ gọi SDK thật lần đầu. Đảm bảo trước đó:

- `claude` chạy được trong terminal (**đã login**), hoặc có `ANTHROPIC_API_KEY`.
- Đã `pip install claude-agent-sdk`.
- `python tools/dump_api.py` in ra chữ ký — để bạn chắc chắn về phiên bản.