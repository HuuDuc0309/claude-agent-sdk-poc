# Workspace cho agent

Đây là `cwd` của subprocess Claude Code (xem `AGENT_WORKDIR`). Agent chỉ đọc/ghi
trong thư mục này, nên bạn có thể thoải mái thử `Bash`, `Edit`, `Write` mà không
sợ đụng vào code của chính repo.

Thử vài prompt:

- `Liệt kê các file trong thư mục này`
- `Tạo file notes.md tóm tắt cấu trúc repo`
- `/help`