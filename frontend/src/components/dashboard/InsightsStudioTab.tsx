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
      <section className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
        <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
          Guided Knowledge Capture
        </div>
        <h2 className="mt-1 text-base font-semibold text-ledger-ink">Career Insights Studio</h2>
        <p className="mt-1 text-xs leading-relaxed text-ledger-muted">
          Add high-signal answers recruiters ask beyond your resume. Each insight is sanitized,
          embedded, and indexed immediately for RAG chat.
        </p>

        <div className="mt-4 flex flex-wrap gap-2">
          {GUIDED_PROMPTS.map((tpl) => (
            <button
              key={tpl.category}
              type="button"
              onClick={() => selectTemplate(tpl)}
              className={`rounded-full px-3 py-1 font-mono text-xs font-medium transition ${
                category === tpl.category
                  ? "border border-ledger-ink/20 bg-ledger-gold text-ledger-ink"
                  : "border border-ledger-ink/12 bg-ledger-canvas text-ledger-muted hover:bg-ledger-low hover:text-ledger-ink"
              }`}
            >
              {tpl.label}
            </button>
          ))}
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3">
          <div>
            <label className="block font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Question Prompt
            </label>
            <input
              type="text"
              required
              placeholder="Question prompt"
              value={questionPrompt}
              onChange={(e) => setQuestionPrompt(e.target.value)}
              className="mt-1 w-full rounded-lg border border-ledger-ink/20 bg-ledger-surface px-3 py-2 text-sm text-ledger-ink focus:outline-none focus:ring-2 focus:ring-ledger-gold"
            />
          </div>
          <div>
            <label className="block font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Grounded Evidence Answer
            </label>
            <textarea
              rows={4}
              required
              placeholder="Write a concise, concrete answer with metrics and architectural reasoning..."
              value={answerText}
              onChange={(e) => setAnswerText(e.target.value)}
              className="mt-1 w-full rounded-lg border border-ledger-ink/20 bg-ledger-surface px-3 py-2 text-sm text-ledger-ink focus:outline-none focus:ring-2 focus:ring-ledger-gold"
            />
          </div>
          {errorMsg && <p className="font-mono text-xs text-ledger-error">{errorMsg}</p>}
          <button
            type="submit"
            disabled={saving || questionPrompt.trim().length < 3 || answerText.trim().length < 5}
            className="inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink hover:bg-ledger-gold-hover disabled:opacity-50"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            Save & Index Insight
          </button>
        </form>
      </section>

      <section className="space-y-3">
        {insights.map((item) => (
          <div key={item.id} className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="rounded border border-ledger-ink/10 bg-ledger-sage px-2 py-0.5 font-mono text-[11px] font-medium text-ledger-sage-ink">
                  {item.category}
                </span>
                <h3 className="mt-2 text-sm font-semibold text-ledger-ink">
                  {item.question_prompt}
                </h3>
                <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-ledger-muted">
                  {item.answer_text}
                </p>
              </div>
              <button
                type="button"
                disabled={deletingId === item.id}
                onClick={() => void handleDelete(item.id)}
                className="rounded p-1.5 text-ledger-muted hover:bg-ledger-error-bg hover:text-ledger-error disabled:opacity-50"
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
