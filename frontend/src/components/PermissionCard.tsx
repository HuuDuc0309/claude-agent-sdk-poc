import { useState } from "react";
import type { PermissionRequest } from "../types";

interface Props {
  request: PermissionRequest;
  /** Còn bao nhiêu yêu cầu khác đang chờ phía sau. */
  queued: number;
  onRespond: (requestId: string, behavior: "allow" | "deny", message?: string) => void;
}

/**
 * Thẻ duyệt tool — trái tim của human-in-the-loop.
 *
 * Trong lúc thẻ này hiện, Claude Code CLI đang ĐỨNG YÊN chờ câu trả lời:
 * callback `can_use_tool` chưa return. Bấm Allow/Deny -> Future được set ->
 * callback return -> CLI chạy tiếp hoặc bỏ tool.
 */
export function PermissionCard({ request, queued, onRespond }: Props) {
  const [expanded, setExpanded] = useState(true);
  const [customReason, setCustomReason] = useState("");

  const pending = request.status === "pending";
  const risky = ["Bash", "Write", "Edit", "NotebookEdit"].includes(request.tool_name);
  const command =
    typeof request.tool_input?.command === "string" ? request.tool_input.command : null;

  if (!pending) {
    return (
      <div className={`permission-card permission-${request.behavior}`}>
        <span className="permission-badge">
          {request.behavior === "allow" ? "✓ Đã cho phép" : "✕ Đã từ chối"}
        </span>
        <span className="permission-tool">{request.tool_name}</span>
      </div>
    );
  }

  return (
    <div className={`permission-card permission-pending ${risky ? "is-risky" : ""}`}>
      <div className="permission-head">
        <span className="permission-badge">Cần duyệt</span>
        <span className="permission-tool">{request.tool_name}</span>
        {request.blocked_path && (
          <span className="permission-path">{request.blocked_path}</span>
        )}
        {queued > 0 && <span className="permission-queued">+{queued} đang chờ</span>}
      </div>

      {request.description && <p className="permission-desc">{request.description}</p>}

      {command ? (
        <pre className="permission-command">{command}</pre>
      ) : (
        expanded && (
          <pre className="permission-input">{JSON.stringify(request.tool_input, null, 2)}</pre>
        )
      )}
      {!command && (
        <button className="permission-toggle" onClick={() => setExpanded(!expanded)}>
          {expanded ? "Ẩn input" : "Xem input đầy đủ"}
        </button>
      )}

      <div className="permission-actions">
        <button
          className="btn btn-allow"
          onClick={() => onRespond(request.request_id, "allow")}
        >
          Cho phép (A)
        </button>
        <button
          className="btn btn-deny"
          onClick={() => onRespond(request.request_id, "deny", customReason || undefined)}
        >
          Từ chối (D)
        </button>
        <input
          className="permission-reason"
          placeholder="Lý do từ chối (tuỳ chọn — model sẽ đọc)"
          value={customReason}
          onChange={(e) => setCustomReason(e.target.value)}
        />
      </div>
    </div>
  );
}