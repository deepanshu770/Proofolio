"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Send, Sparkles } from "lucide-react";

import { getErrorMessage, isAbortError } from "@/lib/api-error";
import { streamRagChat } from "@/lib/sse";
import type { ChatScope, CitationInfo } from "@/lib/types";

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
}

const SCOPE_OPTIONS: { value: ChatScope; label: string }[] = [
  { value: "all", label: "All Sources" },
  { value: "resume_insights", label: "Resume & Insights" },
  { value: "github", label: "GitHub Docs" },
  { value: "papers", label: "Research & Papers" },
];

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
            setMessages(parsed.messages.filter((m) => m.role === "user" || Boolean(m.content)));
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

  const sendQuery = async (queryText: string) => {
    const trimmed = queryText.trim();
    if (!trimmed || isStreaming) return;

    setErrorMsg(null);
    setInput("");
    msgSeqRef.current += 1;
    const seq = msgSeqRef.current;
    const userMsgId = `u-${seq}`;
    const assistantMsgId = `a-${seq}`;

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
      );
    } catch (err) {
      if (isAbortError(err)) {
        setMessages((prev) =>
          prev.filter((m) => !(m.id === assistantMsgId && !m.content)),
        );
        return;
      }
      const msg = getErrorMessage(err, "Failed to stream answer.");
      setErrorMsg(msg);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId && !m.content
            ? { ...m, content: "Unable to complete response." }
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

  const renderCitedText = (content: string, citations: Record<string, CitationInfo> = {}) => {
    const parts = content.split(/(\[C\d+(?:\s*,\s*C\d+)*\])/g);
    return parts.map((part, idx) => {
      if (/^\[C\d+(?:\s*,\s*C\d+)*\]$/.test(part)) {
        const keys = part.match(/C\d+/g) ?? [];
        const validButtons = keys
          .filter((key) => Boolean(citations[key]))
          .map((key, kIdx) => (
            <span key={`${key}-${idx}-${kIdx}`}>
              <button
                type="button"
                onClick={() => onInspectCitation(key, citations[key])}
                className="my-0.5 inline-flex items-center rounded border border-ledger-gold-ink/30 bg-ledger-gold/40 px-1.5 py-0.5 font-mono text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold"
                title={citations[key].section_label}
              >
                [{key}]
              </button>
              <br />
            </span>
          ));
        if (validButtons.length > 0) {
          return <span key={`grp-${idx}`}>{validButtons}</span>;
        }
      }
      return <span key={idx}>{part}</span>;
    });
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-lg border border-ledger-ink/12 bg-ledger-surface">
      <div className="border-b border-ledger-ink/10 bg-ledger-low p-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-ledger-ink">{title}</h2>
            <p className="mt-0.5 text-xs text-ledger-muted">{subtitle}</p>
          </div>
          <Sparkles className="h-4 w-4 text-ledger-gold-ink" />
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {SCOPE_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setScope(opt.value)}
              className={`rounded-full px-2.5 py-1 font-mono text-[11px] font-medium transition ${
                scope === opt.value
                  ? "border border-ledger-ink/20 bg-ledger-gold text-ledger-ink"
                  : "border border-ledger-ink/12 bg-ledger-surface text-ledger-muted hover:bg-ledger-mid hover:text-ledger-ink"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="min-h-[320px] max-h-[540px] flex-1 space-y-4 overflow-y-auto p-4">
        {messages.length === 0 ? (
          <div className="space-y-3">
            <p className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Suggested Evidence Queries
            </p>
            <div className="flex flex-col gap-2">
              {starterPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void sendQuery(prompt)}
                  className="rounded-lg border border-ledger-ink/12 bg-ledger-canvas px-3 py-2.5 text-left text-xs font-medium text-ledger-ink transition hover:border-ledger-ink/25 hover:bg-ledger-low"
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
              className={`rounded-lg p-3.5 text-sm leading-relaxed ${
                msg.role === "user"
                  ? "ml-6 bg-ledger-ink text-ledger-canvas"
                  : "mr-2 border border-ledger-ink/12 bg-ledger-canvas text-ledger-ink"
              }`}
            >
              {msg.role === "user" ? (
                <p>{msg.content}</p>
              ) : (
                <div>
                  <div className="whitespace-pre-wrap">
                    {msg.content ? (
                      renderCitedText(msg.content, msg.citations)
                    ) : (
                      <span className="inline-flex items-center gap-1.5 font-mono text-xs text-ledger-muted">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Retrieving evidence...
                      </span>
                    )}
                  </div>
                  {msg.meta && (
                    <div className="mt-2.5 flex items-center gap-2 border-t border-ledger-ink/10 pt-2 font-mono text-[11px] tabular-nums text-ledger-muted">
                      <span>{msg.meta.latencyMs}ms</span>
                      <span>•</span>
                      <span>{msg.meta.cacheHit ? "Cached" : "Live RAG"}</span>
                      {!msg.meta.answered && (
                        <>
                          <span>•</span>
                          <span className="text-ledger-warn">No verified evidence</span>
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
        <div className="border-t border-ledger-error/25 bg-ledger-error-bg px-4 py-2 text-xs text-ledger-error-ink">
          {errorMsg}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void sendQuery(input);
        }}
        className="flex items-center gap-2 border-t border-ledger-ink/10 bg-ledger-low/60 p-3"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about systems, commits, or papers..."
          disabled={isStreaming}
          className="flex-1 rounded-lg border border-ledger-ink/20 bg-ledger-surface px-3 py-2 text-sm text-ledger-ink placeholder:text-ledger-muted/70 focus:outline-none focus:ring-2 focus:ring-ledger-gold"
        />
        <button
          type="submit"
          disabled={isStreaming || !input.trim()}
          className="inline-flex items-center justify-center rounded-lg border border-ledger-ink/15 bg-ledger-gold p-2.5 text-ledger-ink transition hover:bg-ledger-gold-hover disabled:cursor-not-allowed disabled:opacity-50"
          aria-label="Send question"
        >
          {isStreaming ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
        </button>
      </form>
    </div>
  );
}
