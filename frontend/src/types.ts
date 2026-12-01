// Wire protocol — phải khớp với backend/app/schemas.py.
// Sửa một bên thì sửa cả hai.

export type EventType =
  | "ready"
  | "init"
  | "assistant_text"
  | "thinking"
  | "tool_use"
  | "tool_result"
  | "result"
  | "error"
  | "system"
  | "thinking_progress"
  | "rate_limit"
  | "permission_request"
  | "permission_resolved";

export interface ServerEvent {
  type: EventType;
  session_id: string | null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data: Record<string, any>;
}

export type ClientCommand =
  | { type: "user_message"; text: string }
  | { type: "interrupt" }
  | {
      type: "permission_response";
      request_id: string;
      behavior: "allow" | "deny";
      message?: string | null;
    };

/** Tool đang chờ người dùng duyệt (phase 5). */
export interface PermissionRequest {
  request_id: string;
  tool_name: string;
  tool_input: Record<string, unknown>;
  title?: string | null;
  description?: string | null;
  blocked_path?: string | null;
  agent_id?: string | null;
  /** "pending" khi vừa tới, "resolved" sau khi bấm. */
  status: "pending" | "resolved";
  behavior?: "allow" | "deny";
}

// ---- Kiểu item đã được UI chuẩn hoá từ event ----
export interface TextItem {
  id: string;
  kind: "text";
  text: string;
}

export interface ThinkingItem {
  id: string;
  kind: "thinking";
  text: string;
}

export interface ToolItem {
  id: string; // = tool_use id, dùng để ghép tool_result
  kind: "tool";
  name: string;
  input: unknown;
  status: "running" | "ok" | "error";
  result?: string;
  isError?: boolean;
}

export type ChatItem = TextItem | ThinkingItem | ToolItem;

export interface Turn {
  id: string;
  user: string;
  items: ChatItem[];
  status: "streaming" | "done" | "error";
  result?: ResultSummary;
  error?: string;
}

export interface ResultSummary {
  cost_usd?: number | null;
  duration_ms?: number | null;
  num_turns?: number | null;
  is_error?: boolean;
  subtype?: string;
}

export interface SessionInfo {
  model: string;
  cwd: string;
  permissionMode: string;
  tools: string[];
  slashCommands: SlashCommand[];
  claudeCodeVersion?: string;
  outputStyle?: string;
}

/** get_server_info() -> commands[]: có cả mô tả, không chỉ tên. */
export interface SlashCommand {
  name: string;
  description?: string;
  argumentHint?: string;
  builtin?: boolean;
}