import type { SessionInfo } from "../types";

export function StatusBar({ session }: { session: SessionInfo | null }) {
  if (!session) return <header className="statusbar">Đang kết nối…</header>;
  return (
    <header className="statusbar">
      <span className="status-model">{session.model}</span>
      <span className="status-sep">·</span>
      <span>{session.permissionMode}</span>
      <span className="status-sep">·</span>
      <span className="status-cwd" title={session.cwd}>
        {session.cwd}
      </span>
      <span className="status-spacer" />
      <span>{session.tools.length} tools</span>
      <span className="status-sep">·</span>
      <span>{session.slashCommands.length} slash</span>
      {session.claudeCodeVersion && (
        <>
          <span className="status-sep">·</span>
          <span>CC {session.claudeCodeVersion}</span>
        </>
      )}
    </header>
  );
}