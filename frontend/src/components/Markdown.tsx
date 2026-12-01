/**
 * Markdown renderer tối giản (~120 dòng) cho text của agent.
 *
 * Vì sao tự viết thay vì thư viện: đây là repo học, và ta chỉ cần đúng những
 * gì Claude Code hay in ra — heading, list, code fence, inline code, bold,
 * bảng. Không render raw HTML nên không có đường XSS từ output của model.
 *
 * An toàn: mọi thứ đi qua React text node (tự escape). Chỉ <pre>/<code> dựng
 * bằng thẻ React, không dùng dangerouslySetInnerHTML.
 */
import type { ReactNode } from "react";

export function Markdown({ text }: { text: string }) {
  return <div className="md">{renderBlocks(text)}</div>;
}

// --------------------------------------------------------------------------
// Blocks
// --------------------------------------------------------------------------
type Block =
  | { kind: "p"; lines: string[] }
  | { kind: "code"; lang: string; lines: string[] }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "h"; level: number; text: string }
  | { kind: "table"; header: string[]; rows: string[][] }
  | { kind: "hr" };

function parseBlocks(source: string): Block[] {
  const blocks: Block[] = [];
  const lines = source.split("\n");
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // code fence ```lang ... ```
    const fence = /^```(\w*)\s*$/.exec(line);
    if (fence) {
      const body: string[] = [];
      i++;
      while (i < lines.length && !/^```\s*$/.test(lines[i])) body.push(lines[i++]);
      i++; // bỏ dòng ```
      blocks.push({ kind: "code", lang: fence[1] || "", lines: body });
      continue;
    }

    if (/^#{1,6}\s+/.test(line)) {
      const m = /^(#{1,6})\s+(.*)$/.exec(line)!;
      blocks.push({ kind: "h", level: m[1].length, text: m[2] });
      i++;
      continue;
    }

    if (/^(---|\*\*\*|___)\s*$/.test(line)) {
      blocks.push({ kind: "hr" });
      i++;
      continue;
    }

    // bảng: dòng chứa |, và dòng kế là --- | ---
    if (line.includes("|") && /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1] ?? "") && (lines[i + 1] ?? "").includes("-")) {
      const header = splitRow(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].includes("|")) rows.push(splitRow(lines[i++]));
      blocks.push({ kind: "table", header, rows });
      continue;
    }

    if (/^\s*([-*+])\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*([-*+])\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*([-*+])\s+/, ""));
        i++;
      }
      blocks.push({ kind: "ul", items });
      continue;
    }

    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ""));
        i++;
      }
      blocks.push({ kind: "ol", items });
      continue;
    }

    if (line.trim() === "") {
      i++;
      continue;
    }

    // paragraph: gộp các dòng liền nhau
    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^```/.test(lines[i]) &&
      !/^#{1,6}\s/.test(lines[i]) &&
      !/^\s*([-*+]|\d+[.)])\s+/.test(lines[i])
    ) {
      para.push(lines[i++]);
    }
    blocks.push({ kind: "p", lines: para });
  }

  return blocks;
}

function splitRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function renderBlocks(text: string): ReactNode[] {
  return parseBlocks(text).map((block, index) => <BlockView key={index} block={block} />);
}

function BlockView({ block }: { block: Block }) {
  switch (block.kind) {
    case "code":
      return (
        <pre className="md-code">
          <code data-lang={block.lang}>{block.lines.join("\n")}</code>
        </pre>
      );
    case "h": {
      const Tag = `h${Math.min(block.level + 1, 6)}` as "h2" | "h3" | "h4" | "h5" | "h6";
      return <Tag className="md-h">{inline(block.text)}</Tag>;
    }
    case "ul":
    case "ol": {
      const ListTag = block.kind === "ul" ? "ul" : "ol";
      return (
        <ListTag className="md-list">
          {block.items.map((item, i) => (
            <li key={i}>{inline(item)}</li>
          ))}
        </ListTag>
      );
    }
    case "p":
      // Dòng trống trong nguồn đã chia paragraph; xuống dòng đơn vẫn giữ nguyên.
      return (
        <p className="md-p">
          {block.lines.map((line, i) => (
            <span key={i}>
              {i > 0 && <br />}
              {inline(line)}
            </span>
          ))}
        </p>
      );
    case "table":
      return (
        <div className="md-table-wrap">
          <table className="md-table">
            <thead>
              <tr>
                {block.header.map((cell, i) => (
                  <th key={i}>{inline(cell)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, c) => (
                    <td key={c}>{inline(cell)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "hr":
      return <hr className="md-hr" />;
    default:
      return null;
  }
}

// --------------------------------------------------------------------------
// Inline: `code`, **bold**, *italic*, [link](url)
// --------------------------------------------------------------------------
const INLINE = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\n]+\*)|(\[[^\]]+\]\([^)\s]+\))/;

export function inline(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  let rest = text;
  let key = 0;

  while (rest) {
    const match = INLINE.exec(rest);
    if (!match) {
      parts.push(rest);
      break;
    }
    if (match.index > 0) parts.push(rest.slice(0, match.index));
    const token = match[0];

    if (token.startsWith("`")) {
      parts.push(
        <code className="md-inline-code" key={key++}>
          {token.slice(1, -1)}
        </code>,
      );
    } else if (token.startsWith("**")) {
      parts.push(<strong key={key++}>{inline(token.slice(2, -2))}</strong>);
    } else if (token.startsWith("[")) {
      const m = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(token)!;
      parts.push(
        <a key={key++} href={m[2]} target="_blank" rel="noreferrer noopener">
          {inline(m[1])}
        </a>,
      );
    } else {
      parts.push(<em key={key++}>{inline(token.slice(1, -1))}</em>);
    }
    rest = rest.slice(match.index + token.length);
  }

  return parts;
}