import type { ReactNode } from "react";

/** Wrapper cho các view theo từng phase (phase 3 dùng ChatView). */
export function Shell({ status, children }: { status: string; children: ReactNode }) {
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <strong>Claude Agent SDK</strong>
          <span className="brand-sub">chat POC</span>
        </div>
        <div className={`conn conn-${status}`}>
          <span className="dot" /> {status}
        </div>
        <p className="sidebar-hint">
          Mỗi phiên = một ClaudeSDKClient sống lâu. Slash commands và duyệt tool
          sẽ lần lượt xuất hiện ở các phase sau.
        </p>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}