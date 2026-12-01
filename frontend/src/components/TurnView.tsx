import { useState } from "react";
import type { ChatItem, ToolItem, Turn } from "../types";
import { Markdown } from "./Markdown";

export function TurnView({ turn }: { turn: Turn }) {
  return (
    <section className="turn">
      <div className="user-bubble">{turn.user}</div>
      <div className="agent-block">
        {turn.items.map((item) => (
          <ItemView key={item.id} item={item} />
        ))}
        {turn.status === "streaming" && <StreamingIndicator />}
        {turn.status === "error" && turn.error && (
          <div className="error-box">{turn.error}</div>
        )}
        {turn.result && <ResultFooter result={turn.result} />}
      </div>
    </section>
  );
}

function ItemView({ item }: { item: ChatItem }) {
  switch (item.kind) {
    case "text":
      return <Markdown text={item.text} />;
    case "thinking":
      return (
        <details className="thinking-block">
          <summary>Thinking</summary>
          <pre>{item.text}</pre>
        </details>
      );
    case "tool":
      return <ToolCard tool={item} />;
  }
}

function ToolCard({ tool }: { tool: ToolItem }) {
  const [open, setOpen] = useToolOpen(tool.status);
  return (
    <div className={`tool-card tool-${tool.status}`}>
      <button className="tool-head" onClick={() => setOpen(!open)}>
        <span className={`dot dot-${tool.status}`} />
        <span className="tool-name">{tool.name}</span>
        <span className="tool-summary">{summarizeInput(tool.input)}</span>
        <span className="tool-chevron">{open ? "▾" : "▸"}</span>
      </button>
      {open && (
        <div className="tool-body">
          <Label>Input</Label>
          <pre>{JSON.stringify(tool.input, null, 2)}</pre>
          {tool.result !== undefined && (
            <>
              <Label>{tool.isError ? "Error" : "Result"}</Label>
              <pre>{tool.result}</pre>
            </>
          )}
        </div>
      )}
    </div>
  );
}

/** Tool đang chạy thì mở; vừa xong thì tự thu lại. */
function useToolOpen(status: ToolItem["status"]): [boolean, (v: boolean) => void] {
  const [open, setOpen] = useState(true);
  const [previous, setPrevious] = useState(status);
  if (status !== previous) {
    setPrevious(status);
    if (status !== "running") setOpen(false);
  }
  return [open, setOpen];
}

function StreamingIndicator() {
  return (
    <div className="streaming">
      <span className="pulse" />
      <span>Agent đang làm việc…</span>
    </div>
  );
}

function ResultFooter({ result }: { result: NonNullable<Turn["result"]> }) {
  const parts: string[] = [];
  if (result.num_turns != null) parts.push(`${result.num_turns} turn`);
  if (result.duration_ms != null) parts.push(`${(result.duration_ms / 1000).toFixed(1)}s`);
  if (result.cost_usd != null) parts.push(`$${result.cost_usd.toFixed(4)}`);
  return <div className={`result-footer ${result.is_error ? "is-error" : ""}`}>{parts.join(" · ")}</div>;
}

function Label({ children }: { children: React.ReactNode }) {
  return <div className="label">{children}</div>;
}

/** Tóm tắt input của tool thành một dòng (file path, command, pattern...). */
function summarizeInput(input: unknown): string {
  if (!input || typeof input !== "object") return "";
  const obj = input as Record<string, unknown>;
  const key = ["command", "file_path", "path", "pattern", "url", "query", "description"].find(
    (k) => typeof obj[k] === "string",
  );
  return key ? String(obj[key]) : JSON.stringify(input).slice(0, 80);
}