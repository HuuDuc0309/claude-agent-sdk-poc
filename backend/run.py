"""Điểm khởi động backend, an toàn trên Windows.

Vì sao cần file này?
- Claude Agent SDK spawn Claude Code CLI bằng asyncio subprocess.
- Trên Windows, `asyncio.SelectorEventLoop` KHÔNG hỗ trợ subprocess
  (`NotImplementedError`); chỉ `ProactorEventLoop` mới được.
- `uvicorn app.main:app --reload` (hoặc `--workers > 1`) khiến uvicorn chọn
  SelectorEventLoop trên Windows (xem uvicorn/config.py -> use_subprocess),
  nên SDK sẽ chết ngay khi mở phiên chat.

Cách chạy:
    python run.py            # dev, đúng loop trên Windows
    python run.py --reload   # có hot reload: KHÔNG dùng trên Windows (xem trên)

Linux/macOS: `uvicorn app.main:app --reload` vẫn ổn.
"""

from __future__ import annotations

import asyncio
import sys


def _windows_safe_loop() -> None:
    """Đảm bảo event loop spawn được subprocess (bắt buộc với Agent SDK)."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())


def main() -> None:
    _windows_safe_loop()

    import uvicorn

    reload = "--reload" in sys.argv
    if reload and sys.platform == "win32":
        print(
            "[run.py] CẢNH BÁO: --reload trên Windows buộc uvicorn dùng "
            "SelectorEventLoop, mà loop này không spawn được Claude Code CLI.\n"
            "          Bỏ --reload, hoặc tự restart server khi sửa code.",
            file=sys.stderr,
        )

    port = 8000
    for arg in sys.argv[1:]:
        if arg.startswith("--port="):
            port = int(arg.split("=", 1)[1])

    uvicorn.run("app.main:app", host="127.0.0.1", port=port, reload=reload)


if __name__ == "__main__":
    main()