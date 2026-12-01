import { useRef, useState } from "react";

interface Props {
  disabled: boolean;
  onSend: (text: string) => void;
  onInterrupt: () => void;
  placeholder?: string;
}

/** Ô nhập kiểu terminal: Enter gửi, Shift+Enter xuống dòng, Esc dừng. */
export function Composer({ disabled, onSend, onInterrupt, placeholder }: Props) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  const submit = () => {
    if (!text.trim() || disabled) return;
    onSend(text);
    setText("");
    ref.current?.focus();
  };

  return (
    <div className="composer">
      <textarea
        ref={ref}
        value={text}
        placeholder={placeholder ?? "Hỏi Claude Code…"}
        rows={Math.min(6, Math.max(1, text.split("\n").length))}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submit();
          } else if (e.key === "Escape" && disabled) {
            e.preventDefault();
            onInterrupt();
          }
        }}
      />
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