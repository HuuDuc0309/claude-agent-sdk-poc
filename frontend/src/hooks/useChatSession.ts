import { useCallback, useEffect, useRef, useState } from "react";
import type {
  ChatItem,
  ClientCommand,
  PermissionRequest,
  ResultSummary,
  ServerEvent,
  SessionInfo,
  ToolItem,
  Turn,
} from "../types";

type Status = "connecting" | "ready" | "error";

let counter = 0;
const nextId = () => `id-${++counter}`;

/** Trạng thái một lượt: item đang chờ được append vào đâu. */
interface TurnRef {
  turnId: string;
}

/**
 * Hook giữ một WebSocket tới backend và biến event thành state cho UI.
 *
 * Toàn bộ logic "message SDK -> các item hiển thị" nằm ở đây, UI chỉ render.
 * Đây là chỗ nên đọc khi tìm hiểu cách wire protocol được tiêu thụ.
 */
export function useChatSession() {
  const [status, setStatus] = useState<Status>("connecting");
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false); // đang có lượt chạy
  const [thinkingTokens, setThinkingTokens] = useState(0);
  // Phase 5: hàng đợi yêu cầu duyệt tool. Chỉ hiển thị cái đầu tiên.
  const [approvals, setApprovals] = useState<PermissionRequest[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const busyRef = useRef(false);
  // Lượt đang stream; event đến sau được gắn vào đây.
  const activeTurn = useRef<TurnRef | null>(null);

  const patchActiveTurn = useCallback((fn: (turn: Turn) => Turn) => {
    const ref = activeTurn.current;
    if (!ref) return;
    setTurns((prev) => prev.map((t) => (t.id === ref.turnId ? fn(t) : t)));
  }, []);

  const handleEvent = useCallback(
    (event: ServerEvent) => {
      switch (event.type) {
        case "ready":
          // get_server_info() trả sẵn model/tools/slash commands ngay khi connect.
          setSession({
            model: event.data.model ?? "",
            cwd: event.data.cwd ?? "",
            permissionMode: event.data.permission_mode ?? "",
            tools: event.data.tools ?? [],
            slashCommands: event.data.slash_commands ?? [],
            outputStyle: event.data.output_style,
            claudeCodeVersion: event.data.claude_code_version,
          });
          break;

        case "init":
          // CLI gửi init một lần (backend đã lọc bản lặp). Chỉ bổ sung gì "ready"
          // chưa có, để không ghi đè danh sách slash command có mô tả.
          setSession((prev) => {
            const base = prev ?? {
              model: "",
              cwd: "",
              permissionMode: "",
              tools: [],
              slashCommands: [],
            };
            return {
              ...base,
              model: base.model || event.data.model || "",
              cwd: base.cwd || event.data.cwd || "",
              permissionMode: base.permissionMode || event.data.permission_mode || "",
              tools: base.tools.length ? base.tools : (event.data.tools ?? []),
              claudeCodeVersion: base.claudeCodeVersion || event.data.claude_code_version,
            };
          });
          break;

        case "thinking_progress":
          setThinkingTokens(event.data.tokens ?? 0);
          break;

        case "assistant_text":
          patchActiveTurn((turn) => ({
            ...turn,
            // Text liền nhau gộp vào cùng một item cho dễ đọc.
            items: appendText(turn.items, event.data.text ?? ""),
          }));
          break;

        case "thinking":
          patchActiveTurn((turn) => ({
            ...turn,
            items: [
              ...turn.items,
              { id: nextId(), kind: "thinking", text: event.data.text ?? "" },
            ],
          }));
          break;

        case "tool_use":
          patchActiveTurn((turn) => ({
            ...turn,
            items: [
              ...turn.items,
              {
                id: event.data.id,
                kind: "tool",
                name: event.data.name,
                input: event.data.input,
                status: "running",
              },
            ],
          }));
          break;

        case "tool_result":
          patchActiveTurn((turn) => ({
            ...turn,
            // Ghép theo tool_use_id — chính là id của item tool.
            items: turn.items.map((item) =>
              item.kind === "tool" && item.id === event.data.tool_use_id
                ? {
                    ...item,
                    status: event.data.is_error ? "error" : "ok",
                    result: event.data.content ?? "",
                    isError: Boolean(event.data.is_error),
                  }
                : item,
            ),
          }));
          break;

        case "result": {
          const result: ResultSummary = {
            cost_usd: event.data.cost_usd,
            duration_ms: event.data.duration_ms,
            num_turns: event.data.num_turns,
            is_error: event.data.is_error,
            subtype: event.data.subtype,
          };
          patchActiveTurn((turn) => ({
            ...turn,
            status: result.is_error ? "error" : "done",
            result,
          }));
          activeTurn.current = null;
          busyRef.current = false;
          setBusy(false);
          setThinkingTokens(0);
          break;
        }

        case "error":
          patchActiveTurn((turn) => ({
            ...turn,
            status: "error",
            error: event.data.message ?? "Unknown error",
          }));
          activeTurn.current = null;
          busyRef.current = false;
          setBusy(false);
          break;

        case "system":
          if (event.data.subtype === "session_closed") {
            busyRef.current = false;
            setBusy(false);
          }
          break;

        case "permission_request":
          setApprovals((prev) => [
            ...prev,
            {
              request_id: event.data.request_id,
              tool_name: event.data.tool_name,
              tool_input: event.data.tool_input ?? {},
              title: event.data.title,
              description: event.data.description,
              blocked_path: event.data.blocked_path,
              agent_id: event.data.agent_id,
              status: "pending",
            },
          ]);
          break;

        case "permission_resolved":
          setApprovals((prev) =>
            prev.map((a) =>
              a.request_id === event.data.request_id
                ? { ...a, status: "resolved", behavior: event.data.behavior }
                : a,
            ),
          );
          break;

        default:
          break; // ready / rate_limit: chưa cần hiển thị
      }
    },
    [patchActiveTurn],
  );

  // Mở WebSocket một lần khi mount.
  useEffect(() => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/api/ws/chat`);
    wsRef.current = ws;

    ws.onopen = () => setStatus("ready");
    ws.onclose = () => {
      setStatus("error");
      busyRef.current = false;
      setBusy(false);
    };
    ws.onerror = () => setStatus("error");
    ws.onmessage = (ev) => {
      try {
        handleEvent(JSON.parse(ev.data) as ServerEvent);
      } catch (err) {
        console.error("bad event", err, ev.data);
      }
    };

    return () => ws.close();
  }, [handleEvent]);

  const send = useCallback((command: ClientCommand) => {
    const ws = wsRef.current;
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(command));
  }, []);

  const sendMessage = useCallback(
    (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || busyRef.current) return;
      const turn: Turn = { id: nextId(), user: trimmed, items: [], status: "streaming" };
      activeTurn.current = { turnId: turn.id };
      busyRef.current = true;
      setBusy(true);
      setTurns((prev) => [...prev, turn]);
      send({ type: "user_message", text: trimmed });
    },
    [send],
  );

  const interrupt = useCallback(() => send({ type: "interrupt" }), [send]);

  /** Trả lời một yêu cầu duyệt. Future phía backend sẽ mở khoá CLI ngay. */
  const respondToApproval = useCallback(
    (requestId: string, behavior: "allow" | "deny", message?: string) => {
      setApprovals((prev) =>
        prev.map((a) =>
          a.request_id === requestId ? { ...a, status: "resolved", behavior } : a,
        ),
      );
      send({ type: "permission_response", request_id: requestId, behavior, message });
    },
    [send],
  );

  return {
    status,
    session,
    turns,
    busy,
    thinkingTokens,
    approvals,
    sendMessage,
    interrupt,
    respondToApproval,
  };
}

// ---------------------------------------------------------------------------
// helpers
// ---------------------------------------------------------------------------
/** Gộp text liền nhau vào item text cuối cùng, thay vì mỗi block một bong bóng. */
function appendText(items: ChatItem[], text: string): ChatItem[] {
  if (!text) return items;
  const last = items[items.length - 1];
  if (last && last.kind === "text") {
    return [...items.slice(0, -1), { ...last, text: last.text + text }];
  }
  return [...items, { id: nextId(), kind: "text", text }];
}

export type { ToolItem };