import { useEffect, useRef } from "react";
import { useChatSession } from "./hooks/useChatSession";
import { Composer } from "./components/Composer";
import { PermissionCard } from "./components/PermissionCard";
import { Shell } from "./components/Shell";
import { StatusBar } from "./components/StatusBar";
import { TurnView } from "./components/TurnView";

export function App() {
  const {
    status,
    session,
    turns,
    busy,
    thinkingTokens,
    approvals,
    sendMessage,
    interrupt,
    respondToApproval,
  } = useChatSession();
  const scrollRef = useRef<HTMLDivElement>(null);

  // Yêu cầu duyệt đang chờ hiển thị; khi có thì input tạm khoá.
  const pendingApproval = approvals.find((a) => a.status === "pending");
  const queuedCount = approvals.filter((a) => a.status === "pending").length - 1;

  // Cuộn xuống cuối mỗi khi có nội dung mới.
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [turns, busy, approvals]);

  return (
    <Shell status={status}>
      <StatusBar session={session} />
      <div className="scroll" ref={scrollRef}>
        <div className="scroll-inner">
          {turns.length === 0 && (
            <div className="empty">
              <h1>Chat với Claude Code</h1>
              <p>
                Gõ một prompt, hoặc thử <code>/help</code> để xem các slash command mà
                Claude Code đang cung cấp.
              </p>
            </div>
          )}
          {turns.map((turn) => (
            <TurnView key={turn.id} turn={turn} />
          ))}
          {busy && thinkingTokens > 0 && (
            <div className="thinking-meter">đang nghĩ… ~{thinkingTokens} token</div>
          )}
        </div>
      </div>
      <div className="footer-area">
        {pendingApproval && (
          <PermissionCard
            request={pendingApproval}
            queued={Math.max(0, queuedCount)}
            onRespond={respondToApproval}
          />
        )}
        <Composer
          disabled={busy || status !== "ready" || Boolean(pendingApproval)}
          onSend={sendMessage}
          onInterrupt={interrupt}
          commands={session?.slashCommands ?? []}
          placeholder={
            pendingApproval
              ? "Đang chờ duyệt tool ở trên…"
              : undefined
          }
        />
      </div>
    </Shell>
  );
}