"use client";

import { useEffect, useRef, useState } from "react";
import { Loader2, Send, Sparkles } from "lucide-react";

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
  title = "Evidence Chat",
  subtitle = "Ask technical questions grounded in indexed artifacts.",
}: RagChatPanelProps) {
  const [scope, setScope] = useState<ChatScope>("all");
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hydrated, setHydrated] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const storageKey = `prooffolio:chat:${endpointUrl}`;

  useEffect(() => {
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
    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;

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
      const msg = err instanceof Error ? err.message : "Failed to stream answer.";
      setErrorMsg(msg);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId && !m.content
            ? { ...m, content: "Unable to complete response." }
            : m,
        ),
      );
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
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
                className="mx-0.5 inline-flex items-center rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200 transition hover:bg-emerald-100"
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
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white">
      <div className="border-b border-slate-200 p-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
            <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>
          </div>
          <Sparkles className="h-4 w-4 text-slate-400" />
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {SCOPE_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setScope(opt.value)}
              className={`rounded-full px-2.5 py-1 text-xs font-medium transition ${
                scope === opt.value
                  ? "bg-slate-900 text-white"
                  : "border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4 min-h-[300px] max-h-[520px]">
        {messages.length === 0 ? (
          <div className="space-y-3">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Suggested Prompts
            </p>
            <div className="flex flex-col gap-2">
              {starterPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void sendQuery(prompt)}
                  className="rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2 text-left text-xs text-slate-700 transition hover:border-slate-300 hover:bg-slate-100"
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
              className={`rounded-lg p-3 text-sm leading-relaxed ${
                msg.role === "user"
                  ? "ml-6 bg-slate-900 text-white"
                  : "mr-2 border border-slate-200 bg-slate-50 text-slate-800"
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
                      <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Retrieving evidence...
                      </span>
                    )}
                  </div>
                  {msg.meta && (
                    <div className="mt-2 flex items-center gap-2 border-t border-slate-200/80 pt-1.5 text-[11px] text-slate-500">
                      <span>{msg.meta.latencyMs}ms</span>
                      <span>•</span>
                      <span>{msg.meta.cacheHit ? "Cached" : "Live RAG"}</span>
                      {!msg.meta.answered && (
                        <>
                          <span>•</span>
                          <span className="text-amber-700">No verified evidence</span>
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
        <div className="border-t border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          {errorMsg}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void sendQuery(input);
        }}
        className="flex items-center gap-2 border-t border-slate-200 p-3"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about systems, code, or papers..."
          disabled={isStreaming}
          className="flex-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none"
        />
        <button
          type="submit"
          disabled={isStreaming || !input.trim()}
          className="inline-flex items-center justify-center rounded-lg bg-slate-900 p-2.5 text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
          aria-label="Send question"
        >
          {isStreaming ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
        </button>
      </form>
    </div>
  );
}
