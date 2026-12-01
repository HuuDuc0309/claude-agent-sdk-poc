import { useEffect, useMemo, useRef, useState } from "react";
import type { SlashCommand } from "../types";

interface Props {
  disabled: boolean;
  onSend: (text: string) => void;
  onInterrupt: () => void;
  placeholder?: string;
  /** Slash commands từ get_server_info() (có mô tả + argumentHint). */
  commands: SlashCommand[];
}

const MAX_SUGGESTIONS = 8;

/**
 * Ô nhập kiểu terminal: Enter gửi, Shift+Enter xuống dòng, Esc dừng.
 * Phase 4: gõ "/" ở đầu -> palette gợi ý; ↑↓ chọn, Tab/Enter chấp nhận.
 */
export function Composer({ disabled, onSend, onInterrupt, placeholder, commands }: Props) {
  const [text, setText] = useState("");
  const [highlight, setHighlight] = useState(0);
  const ref = useRef<HTMLTextAreaElement>(null);

  // Chỉ gợi ý khi đang gõ đúng một token bắt đầu bằng "/".
  const query = useMemo(() => {
    const match = /^\/([^\s]*)$/.exec(text);
    return match ? match[1].toLowerCase() : null;
  }, [text]);

  const suggestions = useMemo(() => {
    if (query === null) return [];
    const matches = commands.filter(
      (c) =>
        c.name.toLowerCase().includes(query) ||
        (c.description ?? "").toLowerCase().includes(query),
    );
    // Ưu tiên khớp ĐẦU tên (khi không có, mới xét khớp giữa tên / trong mô tả).
    const rank = (c: SlashCommand) =>
      c.name.toLowerCase().startsWith(query)
        ? 0
        : c.name.toLowerCase().includes(query)
          ? 1
          : 2;
    return matches.sort((a, b) => rank(a) - rank(b)).slice(0, MAX_SUGGESTIONS);
  }, [commands, query]);

  const paletteOpen = suggestions.length > 0 && !disabled;
  const active = Math.min(highlight, Math.max(0, suggestions.length - 1));
  // Gõ đúng tên đầy đủ (vd. "/context") -> Enter phải GỬI, không phải chấp nhận.
  const exactMatch = suggestions[active]?.name.toLowerCase() === query;
  const paletteInterceptsEnter = paletteOpen && !exactMatch;

  useEffect(() => setHighlight(0), [query]);

  const acceptSuggestion = (index: number) => {
    const command = suggestions[index];
    if (!command) return;
    const needsArgs = Boolean(command.argumentHint);
    setText(needsArgs ? `/${command.name} ` : `/${command.name}`);
    ref.current?.focus();
  };

  const submit = () => {
    if (!text.trim() || disabled) return;
    onSend(text);
    setText("");
    ref.current?.focus();
  };

  return (
    <div className="composer">
      <div className="composer-input">
        {paletteOpen && (
          <ul className="palette" role="listbox">
            {suggestions.map((command, index) => (
              <li
                key={command.name}
                role="option"
                aria-selected={index === active}
                className={`palette-item ${index === active ? "is-active" : ""}`}
                onMouseEnter={() => setHighlight(index)}
                onMouseDown={(e) => {
                  e.preventDefault(); // giữ focus ở textarea
                  acceptSuggestion(index);
                }}
              >
                <div className="palette-head">
                  <span className="palette-name">/{command.name}</span>
                  {command.argumentHint && (
                    <span className="palette-hint">{command.argumentHint}</span>
                  )}
                </div>
                {command.description && (
                  <div className="palette-desc">{command.description}</div>
                )}
              </li>
            ))}
          </ul>
        )}
        <textarea
          ref={ref}
          value={text}
          placeholder={placeholder ?? "Hỏi Claude Code… (gõ / để xem lệnh)"}
          rows={Math.min(6, Math.max(1, text.split("\n").length))}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (paletteOpen && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
              e.preventDefault();
              const delta = e.key === "ArrowDown" ? 1 : -1;
              setHighlight((active + delta + suggestions.length) % suggestions.length);
            } else if (paletteInterceptsEnter && (e.key === "Tab" || e.key === "Enter")) {
              e.preventDefault();
              acceptSuggestion(active);
            } else if (e.key === "Escape" && paletteOpen) {
              e.preventDefault();
              setText("");
            } else if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            } else if (e.key === "Escape" && disabled) {
              e.preventDefault();
              onInterrupt();
            }
          }}
        />
      </div>
      <div className="composer-actions">
        {disabled ? (
          <button className="btn btn-stop" onClick={onInterrupt}>
            Stop (Esc)
          </button>
        ) : (
          <button className="btn btn-send" onClick={submit} disabled={!text.trim()}>
            Send (Enter)
          </button>
        )}
      </div>
    </div>
  );
}