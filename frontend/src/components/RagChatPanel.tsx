"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Send, Sparkles } from "lucide-react";

import { RagChatMarkdown } from "@/components/RagChatMarkdown";
import { getErrorMessage, isAbortError } from "@/lib/api-error";
import { streamRagChat } from "@/lib/sse";
import type { ChatHistoryMessage, ChatScope, CitationInfo } from "@/lib/types";

interface RagChatPanelProps {
  endpointUrl: string;
  starterPrompts: string[];
  onInspectCitation: (label: string, citation: CitationInfo) => void;
  title?: string;
  subtitle?: string;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Record<string, CitationInfo>;
  meta?: { latencyMs: number; cacheHit: boolean; answered: boolean };
  isError?: boolean;
}

const SCOPE_OPTIONS: { value: ChatScope; label: string }[] = [
  { value: "all", label: "All Sources" },
  { value: "resume_insights", label: "Resume & Insights" },
  { value: "github", label: "GitHub Docs" },
  { value: "papers", label: "Research & Papers" },
];

const MAX_HISTORY_TURNS = 6;
const MAX_HISTORY_MSG_CHARS = 450;

function createMessageId(prefix: "u" | "a", seq: number): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${seq}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `${prefix}-${seq}-${Date.now().toString(36)}`;
}

export function RagChatPanel({
  endpointUrl,
  starterPrompts,
  onInspectCitation,
  title = "Interrogate Candidate Evidence",
  subtitle = "Ask technical questions grounded in indexed artifacts.",
}: RagChatPanelProps) {
  const [scope, setScope] = useState<ChatScope>("all");
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hydrated, setHydrated] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const messagesContainerRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);
  const msgSeqRef = useRef(0);
  const storageKey = `prooffolio:chat:${endpointUrl}`;

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        const raw = window.sessionStorage.getItem(storageKey);
        if (raw) {
          const parsed = JSON.parse(raw) as {
            scope?: ChatScope;
            input?: string;
            messages?: ChatMessage[];
          };
          if (parsed.scope) setScope(parsed.scope);
          if (typeof parsed.input === "string") setInput(parsed.input);
          if (Array.isArray(parsed.messages)) {
            const seenIds = new Set<string>();
            let maxSeq = msgSeqRef.current;
            const restored = parsed.messages
              .filter((m) => m.role === "user" || Boolean(m.content))
              .map((m) => {
                const match = /^[ua]-(\d+)(?:-|$)/.exec(m.id ?? "");
                if (match) {
                  maxSeq = Math.max(maxSeq, Number(match[1]));
                }
                let id = m.id;
                if (!id || seenIds.has(id)) {
                  maxSeq += 1;
                  id = createMessageId(m.role === "user" ? "u" : "a", maxSeq);
                }
                seenIds.add(id);
                return id === m.id ? m : { ...m, id };
              });
            msgSeqRef.current = maxSeq;
            setMessages(restored);
          }
        }
      } catch {
        // ignore invalid sessionStorage state
      } finally {
        setHydrated(true);
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [storageKey]);

  useEffect(() => {
    if (!hydrated || isStreaming) return;
    try {
      window.sessionStorage.setItem(
        storageKey,
        JSON.stringify({
          scope,
          input,
          messages: messages.filter((m) => m.role === "user" || Boolean(m.content)),
        }),
      );
    } catch {
      // ignore storage quota errors
    }
  }, [hydrated, isStreaming, storageKey, scope, input, messages]);

  useEffect(() => {
    const el = messagesContainerRef.current;
    if (!el || !stickToBottomRef.current) return;
    el.scrollTop = el.scrollHeight;
  }, [messages]);

  const sendQuery = async (queryText: string) => {
    const trimmed = queryText.trim();
    if (!trimmed || isStreaming) return;
    stickToBottomRef.current = true;

    const historyPayload: ChatHistoryMessage[] = messages
      .filter((m) => !m.isError && Boolean(m.content.trim()))
      .slice(-MAX_HISTORY_TURNS)
      .map((m) => ({
        role: m.role,
        content: m.content.trim().slice(0, MAX_HISTORY_MSG_CHARS),
      }));

    setErrorMsg(null);
    setInput("");
    msgSeqRef.current += 1;
    const seq = msgSeqRef.current;
    const userMsgId = createMessageId("u", seq);
    const assistantMsgId = createMessageId("a", seq);

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: trimmed },
      { id: assistantMsgId, role: "assistant", content: "", citations: {} },
    ]);
    setIsStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamRagChat(
        endpointUrl,
        trimmed,
        scope,
        {
          onCitations: (citationsMap) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, citations: citationsMap } : m,
              ),
            );
          },
          onToken: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, content: m.content + delta } : m,
              ),
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      meta: {
                        latencyMs: done.latency_ms,
                        cacheHit: done.cache_hit,
                        answered: done.answered,
                      },
                    }
                  : m,
              ),
            );
          },
        },
        controller.signal,
        historyPayload,
      );
    } catch (err) {
      if (isAbortError(err)) {
        setMessages((prev) =>
          prev.filter((m) => !(m.id === assistantMsgId && !m.content)),
        );
        return;
      }
      const msg = getErrorMessage(
        err,
        "Gemini model is not responding due to free-tier limits. Stopping response — please try again shortly.",
      );
      setErrorMsg(msg);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? m.content
              ? { ...m, isError: true }
              : { ...m, content: msg, isError: true }
            : m,
        ),
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setIsStreaming(false);
      }
    }
  };

  return (
    <div className="flex max-h-[calc(100dvh-6.5rem)] flex-col overflow-hidden rounded-2xl border border-[var(--rule)] bg-[var(--card)] lg:max-h-[calc(100dvh-7rem)]">
      <div className="shrink-0 border-b border-[var(--rule)] bg-[var(--surface-low)] px-5 py-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="font-serif text-xl font-normal leading-tight tracking-[-0.015em] text-[var(--ink)]">
              {title}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">{subtitle}</p>
          </div>
          <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-[var(--rule)] bg-[var(--card)] text-[var(--accent-gold-ink)]">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          </span>
        </div>

        <div
          role="group"
          aria-label="Evidence scope"
          className="mt-3.5 flex flex-wrap gap-1.5"
        >
          {SCOPE_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              aria-pressed={scope === opt.value}
              onClick={() => setScope(opt.value)}
              className={`rounded-full px-3 py-1 font-mono text-[11px] font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                scope === opt.value
                  ? "border border-[var(--ink)] bg-[var(--ink)] text-[var(--paper)]"
                  : "border border-[var(--rule)] bg-[var(--card)] text-[var(--soft)] hover:border-[var(--ink)]/35 hover:text-[var(--ink)]"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div
        ref={messagesContainerRef}
        onScroll={(e) => {
          const el = e.currentTarget;
          stickToBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
        }}
        className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5"
      >
        {messages.length === 0 ? (
          <div className="space-y-3">
            <p className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Suggested Evidence Queries
            </p>
            <div className="flex flex-col gap-2">
              {starterPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void sendQuery(prompt)}
                  className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] px-3.5 py-2.5 text-left text-xs font-medium leading-relaxed text-[var(--ink)] transition hover:border-[var(--accent-ochre)]/60 hover:bg-[var(--surface-low)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`text-sm leading-relaxed ${
                msg.role === "user"
                  ? "ml-6 rounded-2xl rounded-tr-sm bg-[var(--ink)] px-4 py-3 text-[var(--paper)]"
                  : msg.isError
                    ? "mr-2 rounded-2xl rounded-tl-sm border border-[var(--error-ink)]/35 bg-[var(--error-bg)] px-4 py-3.5 text-[var(--error-ink)]"
                    : "mr-2 rounded-2xl rounded-tl-sm border border-[var(--rule)] bg-[var(--paper)] px-4 py-3.5 text-[var(--ink)]"
              }`}
            >
              {msg.role === "user" ? (
                <p className="whitespace-pre-wrap">{msg.content}</p>
              ) : (
                <div>
                  <div>
                    {msg.content ? (
                      <RagChatMarkdown
                        content={msg.content}
                        citations={msg.citations}
                        onInspectCitation={onInspectCitation}
                      />
                    ) : (
                      <span className="inline-flex items-center gap-1.5 font-mono text-xs text-[var(--soft)]">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        Retrieving evidence...
                      </span>
                    )}
                  </div>
                  {msg.meta && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[var(--rule)] pt-2 font-mono text-[11px] tabular-nums text-[var(--quiet)]">
                      <span>{msg.meta.latencyMs}ms</span>
                      <span aria-hidden="true">&middot;</span>
                      <span>{msg.meta.cacheHit ? "Cached" : "Live RAG"}</span>
                      {!msg.meta.answered && (
                        <>
                          <span aria-hidden="true">&middot;</span>
                          <span className="text-[var(--warn-ink)]">No verified evidence</span>
                        </>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="shrink-0 border-t border-[var(--error-ink)]/25 bg-[var(--error-bg)] px-5 py-2.5 text-xs text-[var(--error-ink)]"
        >
          {errorMsg}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void sendQuery(input);
        }}
        className="flex shrink-0 items-center gap-2 border-t border-[var(--rule)] bg-[var(--surface-low)] p-3.5"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about systems, commits, or papers..."
          disabled={isStreaming}
          className="flex-1 rounded-full border border-[var(--rule)] bg-[var(--paper)] px-4 py-2 text-sm text-[var(--ink)] placeholder:text-[var(--quiet)] focus:border-[var(--accent-ochre)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ochre)]/40 disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={isStreaming || !input.trim()}
          className="btn-pill-gold h-9 w-9 shrink-0 disabled:cursor-not-allowed disabled:opacity-45"
          aria-label="Send question"
        >
          {isStreaming ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <Send className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </form>
    </div>
  );
}
