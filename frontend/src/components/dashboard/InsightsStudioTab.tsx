"use client";

import { useState } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";

import { apiRequest, getErrorMessage } from "@/lib/api-error";
import type { CareerInsightResponse } from "@/lib/types";

interface InsightsStudioTabProps {
  insights: CareerInsightResponse[];
  onRefresh: () => Promise<void>;
}

const GUIDED_PROMPTS = [
  {
    category: "hardest_problem",
    label: "Hardest Problem",
    prompt: "What is the hardest engineering bottleneck you solved and how?",
  },
  {
    category: "architecture_tradeoff",
    label: "Architecture Trade-off",
    prompt: "Describe an important system design trade-off you made and why.",
  },
  {
    category: "target_role",
    label: "Target Roles",
    prompt: "What engineering roles, domains, and technical challenges are you targeting?",
  },
  {
    category: "availability",
    label: "Availability",
    prompt: "What is your availability, location preference, and work setup?",
  },
  {
    category: "custom",
    label: "Custom Insight",
    prompt: "",
  },
] as const;

const FIELD_CLASS =
  "mt-1.5 w-full rounded-xl border border-[var(--rule)] bg-[var(--paper)] px-3.5 py-2.5 text-sm text-[var(--ink)] placeholder:text-[var(--soft)]/65 transition-colors focus:border-[var(--ink)] focus:outline-none";

export function InsightsStudioTab({ insights, onRefresh }: InsightsStudioTabProps) {
  const [category, setCategory] = useState<string>("hardest_problem");
  const [questionPrompt, setQuestionPrompt] = useState<string>(GUIDED_PROMPTS[0].prompt);
  const [answerText, setAnswerText] = useState("");
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const selectTemplate = (tpl: (typeof GUIDED_PROMPTS)[number]) => {
    setCategory(tpl.category);
    if (tpl.prompt) {
      setQuestionPrompt(tpl.prompt);
    } else {
      setQuestionPrompt("");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!questionPrompt.trim() || !answerText.trim()) {
      setErrorMsg("Both a question prompt and evidence answer are required.");
      return;
    }
    setSaving(true);
    setErrorMsg(null);
    try {
      await apiRequest("/api/backend/candidate/insights", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category,
          question_prompt: questionPrompt.trim(),
          answer_text: answerText.trim(),
        }),
        fallbackError: "Failed to index career insight.",
      });
      setAnswerText("");
      await onRefresh();
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "Failed to save insight."));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (deletingId) return;
    setDeletingId(id);
    setErrorMsg(null);
    try {
      await apiRequest(`/api/backend/candidate/insights/${id}`, {
        method: "DELETE",
        fallbackError: "Failed to delete career insight.",
      });
      await onRefresh();
    } catch (err) {
      setErrorMsg(getErrorMessage(err, "Failed to delete career insight."));
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
        <div className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--soft)]">
          Guided Knowledge Capture
        </div>
        <h2 className="mt-1.5 font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
          Career Insights Studio
        </h2>
        <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
          Add high-signal answers recruiters ask beyond your resume. Each insight is sanitized,
          embedded, and indexed immediately for RAG chat.
        </p>

        <div className="mt-5 flex flex-wrap gap-2">
          {GUIDED_PROMPTS.map((tpl) => {
            const isSelected = category === tpl.category;
            return (
              <button
                key={tpl.category}
                type="button"
                aria-pressed={isSelected}
                onClick={() => selectTemplate(tpl)}
                className={`rounded-full px-3.5 py-1.5 font-mono text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                  isSelected
                    ? "bg-[var(--ink)] text-[var(--paper)]"
                    : "border border-[var(--rule)] bg-[var(--paper)] text-[var(--soft)] hover:border-[color-mix(in_srgb,var(--ink)_32%,transparent)] hover:text-[var(--ink)]"
                }`}
              >
                {tpl.label}
              </button>
            );
          })}
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="insight-question-prompt"
              className="block font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--soft)]"
            >
              Question Prompt
            </label>
            <input
              id="insight-question-prompt"
              type="text"
              required
              placeholder="Question prompt"
              value={questionPrompt}
              onChange={(e) => setQuestionPrompt(e.target.value)}
              className={FIELD_CLASS}
            />
          </div>
          <div>
            <label
              htmlFor="insight-answer-text"
              className="block font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--soft)]"
            >
              Grounded Evidence Answer
            </label>
            <textarea
              id="insight-answer-text"
              rows={4}
              required
              placeholder="Write a concise, concrete answer with metrics and architectural reasoning..."
              value={answerText}
              onChange={(e) => setAnswerText(e.target.value)}
              className={FIELD_CLASS}
            />
          </div>
          {errorMsg && (
            <p className="font-mono text-xs font-medium text-[var(--error-ink)]">{errorMsg}</p>
          )}
          <button
            type="submit"
            disabled={saving || questionPrompt.trim().length < 3 || answerText.trim().length < 5}
            className="btn-pill-gold px-4 py-2.5 text-xs disabled:cursor-not-allowed disabled:opacity-50"
          >
            {saving ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Plus className="h-3.5 w-3.5" />
            )}
            Save &amp; Index Insight
          </button>
        </form>
      </section>

      <section className="space-y-3">
        {insights.map((item) => (
          <div
            key={item.id}
            className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6"
          >
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <span className="inline-flex rounded-full border border-[var(--rule)] bg-[var(--ledger-sage)] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ledger-sage-ink)]">
                  {item.category}
                </span>
                <h3 className="mt-2.5 font-serif text-lg font-normal leading-snug tracking-[-0.01em] text-[var(--ink)]">
                  {item.question_prompt}
                </h3>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-[var(--soft)]">
                  {item.answer_text}
                </p>
              </div>
              <button
                type="button"
                disabled={deletingId === item.id}
                onClick={() => void handleDelete(item.id)}
<<<<<<< HEAD
                className="shrink-0 rounded-lg p-2 text-[var(--soft)] transition-colors hover:bg-[var(--error-bg)] hover:text-[var(--error-ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
=======
                className="rounded p-1.5 text-ledger-muted hover:bg-ledger-error-bg hover:text-ledger-error disabled:opacity-50"
>>>>>>> cleaning
                aria-label="Delete insight"
              >
                {deletingId === item.id ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Trash2 className="h-4 w-4" />
                )}
              </button>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
