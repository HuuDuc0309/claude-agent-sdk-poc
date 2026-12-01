import { useEffect, useRef } from "react";
import { useChatSession } from "./hooks/useChatSession";
import { Composer } from "./components/Composer";
import { Shell } from "./components/Shell";
import { StatusBar } from "./components/StatusBar";
import { TurnView } from "./components/TurnView";

export function App() {
  const { status, session, turns, busy, thinkingTokens, sendMessage, interrupt } = useChatSession();
  const scrollRef = useRef<HTMLDivElement>(null);

  // Cuộn xuống cuối mỗi khi có nội dung mới.
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [turns, busy]);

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
      <Composer
        disabled={busy || status !== "ready"}
        onSend={sendMessage}
        onInterrupt={interrupt}
        commands={session?.slashCommands ?? []}
      />
    </Shell>
  );
}