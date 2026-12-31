"use client";

import { Fragment, type ReactNode } from "react";

import { sanitizeExternalHref } from "@/lib/sse";
import type { CitationInfo } from "@/lib/types";

interface RagChatMarkdownProps {
  content: string;
  citations?: Record<string, CitationInfo>;
  onInspectCitation: (label: string, citation: CitationInfo) => void;
}

interface ListItem {
  text: string;
  subList?: {
    ordered: boolean;
    items: string[];
  };
}

type MarkdownBlock =
  | { type: "heading"; level: 1 | 2 | 3 | 4; text: string }
  | { type: "code"; lang: string; code: string }
  | { type: "blockquote"; lines: string[] }
  | { type: "list"; ordered: boolean; items: ListItem[] }
  | { type: "hr" }
  | { type: "paragraph"; lines: string[] };

const FENCE_OPEN_RE = /^\s*```(.*)$/;
const FENCE_CLOSE_RE = /^\s*```\s*$/;
const HEADING_RE = /^\s*(#{1,4})\s+(.+?)\s*#*$/;
const HR_RE = /^\s*(?:---|\*\*\*|___)\s*$/;
const BLOCKQUOTE_RE = /^\s*>\s?(.*)$/;
const LIST_ITEM_RE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const CITATION_PREFIX_RE = /^\[(C\d+(?:\s*,\s*C\d+)*)\](?!\()/;
const LINK_PREFIX_RE = /^\[([^\]\n]+)\]\(([^)\s]+(?:\([^)\s]*\)[^)\s]*)*)\)/;
const INLINE_TRIGGER_RE = /[*_`[]/;

function isBlockStart(line: string): boolean {
  return (
    FENCE_OPEN_RE.test(line) ||
    HEADING_RE.test(line) ||
    HR_RE.test(line) ||
    BLOCKQUOTE_RE.test(line) ||
    LIST_ITEM_RE.test(line)
  );
}

function parseMarkdownBlocks(markdown: string): MarkdownBlock[] {
  const lines = markdown.replace(/\r\n?/g, "\n").split("\n");
  const blocks: MarkdownBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (!line.trim()) {
      i += 1;
      continue;
    }

    const fenceMatch = FENCE_OPEN_RE.exec(line);
    if (fenceMatch) {
      const lang = fenceMatch[1].trim();
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !FENCE_CLOSE_RE.test(lines[i])) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length && FENCE_CLOSE_RE.test(lines[i])) {
        i += 1;
      }
      blocks.push({ type: "code", lang, code: codeLines.join("\n") });
      continue;
    }

    const headingMatch = HEADING_RE.exec(line);
    if (headingMatch) {
      blocks.push({
        type: "heading",
        level: headingMatch[1].length as 1 | 2 | 3 | 4,
        text: headingMatch[2],
      });
      i += 1;
      continue;
    }

    if (HR_RE.test(line)) {
      blocks.push({ type: "hr" });
      i += 1;
      continue;
    }

    const quoteMatch = BLOCKQUOTE_RE.exec(line);
    if (quoteMatch) {
      const quoteLines: string[] = [];
      while (i < lines.length) {
        const qm = BLOCKQUOTE_RE.exec(lines[i]);
        if (!qm) break;
        quoteLines.push(qm[1]);
        i += 1;
      }
      blocks.push({ type: "blockquote", lines: quoteLines });
      continue;
    }

    const listMatch = LIST_ITEM_RE.exec(line);
    if (listMatch) {
      const baseIndent = listMatch[1].length;
      const ordered = /^\d/.test(listMatch[2]);
      const items: ListItem[] = [];

      while (i < lines.length) {
        const current = lines[i];
        if (!current.trim()) break;

        const lm = LIST_ITEM_RE.exec(current);
        if (lm) {
          const indent = lm[1].length;
          const itemOrdered = /^\d/.test(lm[2]);
          const itemText = lm[3];

          if (indent > baseIndent + 1 && items.length > 0) {
            const lastItem = items[items.length - 1];
            if (!lastItem.subList) {
              lastItem.subList = { ordered: itemOrdered, items: [itemText] };
            } else {
              lastItem.subList.items.push(itemText);
            }
            i += 1;
            continue;
          }

          if (indent <= baseIndent + 1 && itemOrdered === ordered) {
            items.push({ text: itemText });
            i += 1;
            continue;
          }

          break;
        }

        if (/^\s{2,}\S/.test(current) && items.length > 0) {
          const lastItem = items[items.length - 1];
          if (lastItem.subList && lastItem.subList.items.length > 0) {
            const lastIdx = lastItem.subList.items.length - 1;
            lastItem.subList.items[lastIdx] += ` ${current.trim()}`;
          } else {
            lastItem.text += ` ${current.trim()}`;
          }
          i += 1;
          continue;
        }

        break;
      }

      blocks.push({ type: "list", ordered, items });
      continue;
    }

    const paraLines: string[] = [];
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) {
      paraLines.push(lines[i]);
      i += 1;
    }
    if (paraLines.length > 0) {
      blocks.push({ type: "paragraph", lines: paraLines });
    }
  }

  return blocks;
}

function findClosingSingleStar(text: string, from: number): number {
  let idx = from;
  while (idx < text.length) {
    const found = text.indexOf("*", idx);
    if (found === -1) return -1;
    if (text[found + 1] === "*") {
      idx = found + 2;
      continue;
    }
    if (found > from && !/\s/.test(text[found - 1])) {
      return found;
    }
    idx = found + 1;
  }
  return -1;
}

function findClosingUnderscore(text: string, from: number): number {
  let idx = from;
  while (idx < text.length) {
    const found = text.indexOf("_", idx);
    if (found === -1) return -1;
    const prevOk = found > from && !/\s/.test(text[found - 1]);
    const nextChar = text[found + 1];
    const nextOk = !nextChar || /[\s.,;:!?)\]"']/.test(nextChar);
    if (prevOk && nextOk) {
      return found;
    }
    idx = found + 1;
  }
  return -1;
}

function renderInline(
  text: string,
  citations: Record<string, CitationInfo>,
  onInspectCitation: (label: string, citation: CitationInfo) => void,
  keyPrefix: string,
): ReactNode[] {
  const nodes: ReactNode[] = [];
  let plainBuf = "";
  let pos = 0;
  let seq = 0;

  const flushPlain = () => {
    if (plainBuf) {
      nodes.push(<Fragment key={`${keyPrefix}-t-${seq++}`}>{plainBuf}</Fragment>);
      plainBuf = "";
    }
  };

  while (pos < text.length) {
    if (text[pos] === "`") {
      const close = text.indexOf("`", pos + 1);
      if (close > pos + 1) {
        flushPlain();
        nodes.push(
          <code
            key={`${keyPrefix}-c-${seq++}`}
            className="rounded bg-[var(--surface-mid)] px-1 py-0.5 font-mono text-[0.85em] text-[var(--ink)]"
          >
            {text.slice(pos + 1, close)}
          </code>,
        );
        pos = close + 1;
        continue;
      }
    }

    if (text.startsWith("**", pos) && pos + 2 < text.length && !/[\s*]/.test(text[pos + 2])) {
      const close = text.indexOf("**", pos + 2);
      if (close > pos + 2 && !/\s/.test(text[close - 1])) {
        flushPlain();
        const inner = text.slice(pos + 2, close);
        nodes.push(
          <strong key={`${keyPrefix}-b-${seq++}`} className="font-semibold text-[var(--ink)]">
            {renderInline(inner, citations, onInspectCitation, `${keyPrefix}-b-${seq}`)}
          </strong>,
        );
        pos = close + 2;
        continue;
      }
    }

    if (text[pos] === "*" && !text.startsWith("**", pos)) {
      if (pos + 1 < text.length && !/\s/.test(text[pos + 1])) {
        const close = findClosingSingleStar(text, pos + 1);
        if (close > pos + 1) {
          flushPlain();
          const inner = text.slice(pos + 1, close);
          nodes.push(
            <em key={`${keyPrefix}-i-${seq++}`} className="italic">
              {renderInline(inner, citations, onInspectCitation, `${keyPrefix}-i-${seq}`)}
            </em>,
          );
          pos = close + 1;
          continue;
        }
      }
    }

    if (
      text[pos] === "_" &&
      !text.startsWith("__", pos) &&
      (pos === 0 || /[\s(["']/.test(text[pos - 1])) &&
      pos + 1 < text.length &&
      !/[\s_]/.test(text[pos + 1])
    ) {
      const close = findClosingUnderscore(text, pos + 1);
      if (close > pos + 1) {
        flushPlain();
        const inner = text.slice(pos + 1, close);
        nodes.push(
          <em key={`${keyPrefix}-u-${seq++}`} className="italic">
            {renderInline(inner, citations, onInspectCitation, `${keyPrefix}-u-${seq}`)}
          </em>,
        );
        pos = close + 1;
        continue;
      }
    }

    if (text[pos] === "[") {
      const rest = text.slice(pos);
      const citMatch = CITATION_PREFIX_RE.exec(rest);
      if (citMatch) {
        const keys = citMatch[1].match(/C\d+/g) ?? [];
        const validKeys = keys.filter((key) => Boolean(citations[key]));
        if (validKeys.length > 0) {
          flushPlain();
          nodes.push(
            <span key={`${keyPrefix}-cit-${seq++}`}>
              {validKeys.map((key, kIdx) => (
                <button
                  key={`${keyPrefix}-cit-${seq}-${key}-${kIdx}`}
                  type="button"
                  onClick={() => onInspectCitation(key, citations[key])}
                  className="mx-0.5 inline-flex items-center rounded-md border border-[var(--accent-ochre)]/40 bg-[var(--accent-gold)]/25 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--ink)] transition hover:bg-[var(--accent-gold)]/45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
                  title={citations[key].section_label}
                >
                  [{key}]
                </button>
              ))}
            </span>,
          );
          pos += citMatch[0].length;
          continue;
        }
      }

      const linkMatch = LINK_PREFIX_RE.exec(rest);
      if (linkMatch) {
        flushPlain();
        const label = linkMatch[1];
        const safeHref = sanitizeExternalHref(linkMatch[2]);
        const linkChildren = renderInline(
          label,
          citations,
          onInspectCitation,
          `${keyPrefix}-a-${seq}`,
        );
        if (safeHref) {
          nodes.push(
            <a
              key={`${keyPrefix}-a-${seq++}`}
              href={safeHref}
              target="_blank"
              rel="noopener noreferrer"
              className="underline decoration-[var(--rule)] underline-offset-2 transition-colors hover:decoration-[var(--accent-ochre)]"
            >
              {linkChildren}
            </a>,
          );
        } else {
          nodes.push(<Fragment key={`${keyPrefix}-a-${seq++}`}>{linkChildren}</Fragment>);
        }
        pos += linkMatch[0].length;
        continue;
      }
    }

    plainBuf += text[pos];
    pos += 1;

    const nextRel = text.slice(pos).search(INLINE_TRIGGER_RE);
    if (nextRel === -1) {
      plainBuf += text.slice(pos);
      break;
    }
    if (nextRel > 0) {
      plainBuf += text.slice(pos, pos + nextRel);
      pos += nextRel;
    }
  }

  flushPlain();
  return nodes;
}

function renderLines(
  lines: string[],
  citations: Record<string, CitationInfo>,
  onInspectCitation: (label: string, citation: CitationInfo) => void,
  keyPrefix: string,
): ReactNode[] {
  return lines.map((line, idx) => (
    <Fragment key={`${keyPrefix}-ln-${idx}`}>
      {idx > 0 && <br />}
      {renderInline(line, citations, onInspectCitation, `${keyPrefix}-ln-${idx}`)}
    </Fragment>
  ));
}

export function RagChatMarkdown({
  content,
  citations = {},
  onInspectCitation,
}: RagChatMarkdownProps) {
  const blocks = parseMarkdownBlocks(content);

  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {blocks.map((block, idx) => {
        const blockKey = `blk-${idx}`;

        if (block.type === "heading") {
          const sizeClass =
            block.level <= 2
              ? "pt-0.5 text-[13px] font-semibold leading-snug text-[var(--ink)]"
              : "pt-0.5 text-xs font-semibold leading-snug text-[var(--soft)]";
          return (
            <p key={blockKey} className={sizeClass}>
              {renderInline(block.text, citations, onInspectCitation, blockKey)}
            </p>
          );
        }

        if (block.type === "code") {
          return (
            <pre
              key={blockKey}
              className="overflow-x-auto rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] px-3 py-2 font-mono text-xs leading-relaxed text-[var(--ink)]"
            >
              <code data-lang={block.lang || undefined}>{block.code}</code>
            </pre>
          );
        }

        if (block.type === "hr") {
          return <hr key={blockKey} className="border-0 border-t border-[var(--rule)]" />;
        }

        if (block.type === "blockquote") {
          return (
            <blockquote
              key={blockKey}
              className="border-l-2 border-[var(--accent-ochre)]/60 pl-2.5 text-[var(--soft)]"
            >
              {renderLines(block.lines, citations, onInspectCitation, blockKey)}
            </blockquote>
          );
        }

        if (block.type === "list") {
          const ListTag = block.ordered ? "ol" : "ul";
          const listClass = block.ordered
            ? "list-decimal space-y-1 pl-4 marker:font-mono marker:text-xs marker:text-[var(--quiet)]"
            : "list-disc space-y-1 pl-4 marker:text-[var(--quiet)]";

          return (
            <ListTag key={blockKey} className={listClass}>
              {block.items.map((item, itemIdx) => (
                <li key={`${blockKey}-li-${itemIdx}`} className="pl-0.5">
                  {renderInline(item.text, citations, onInspectCitation, `${blockKey}-li-${itemIdx}`)}
                  {item.subList && (() => {
                    const SubListTag = item.subList.ordered ? "ol" : "ul";
                    return (
                      <SubListTag
                        className={
                          item.subList.ordered
                            ? "mt-1 list-decimal space-y-0.5 pl-4 marker:font-mono marker:text-xs marker:text-[var(--quiet)]"
                            : "mt-1 list-[circle] space-y-0.5 pl-4 marker:text-[var(--quiet)]"
                        }
                      >
                        {item.subList.items.map((sub, subIdx) => (
                          <li key={`${blockKey}-li-${itemIdx}-sub-${subIdx}`} className="pl-0.5">
                            {renderInline(
                              sub,
                              citations,
                              onInspectCitation,
                              `${blockKey}-li-${itemIdx}-sub-${subIdx}`,
                            )}
                          </li>
                        ))}
                      </SubListTag>
                    );
                  })()}
                </li>
              ))}
            </ListTag>
          );
        }

        return (
          <p key={blockKey}>
            {renderLines(block.lines, citations, onInspectCitation, blockKey)}
          </p>
        );
      })}
    </div>
  );
}
