"use client";

import { useState } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";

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
    if (!questionPrompt.trim() || !answerText.trim()) return;
    setSaving(true);
    setErrorMsg(null);
    try {
      const resp = await fetch("/api/backend/candidate/insights", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category,
          question_prompt: questionPrompt.trim(),
          answer_text: answerText.trim(),
        }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => null);
        throw new Error(err?.detail || "Failed to index career insight.");
      }
      setAnswerText("");
      await onRefresh();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save insight.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    await fetch(`/api/backend/candidate/insights/${id}`, { method: "DELETE" });
    await onRefresh();
  };

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">Career Insights Studio</h2>
        <p className="mt-1 text-xs text-slate-500">
          Add high-signal answers recruiters ask about beyond your resume. Each insight is
          immediately sanitized, embedded, and indexed for RAG chat.
        </p>

        <div className="mt-4 flex flex-wrap gap-2">
          {GUIDED_PROMPTS.map((tpl) => (
            <button
              key={tpl.category}
              type="button"
              onClick={() => selectTemplate(tpl)}
              className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                category === tpl.category
                  ? "bg-slate-900 text-white"
                  : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
              }`}
            >
              {tpl.label}
            </button>
          ))}
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3">
          <input
            type="text"
            required
            placeholder="Question prompt"
            value={questionPrompt}
            onChange={(e) => setQuestionPrompt(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
          />
          <textarea
            rows={4}
            required
            placeholder="Write a concise, concrete answer with metrics and architectural reasoning..."
            value={answerText}
            onChange={(e) => setAnswerText(e.target.value)}
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
          />
          {errorMsg && <p className="text-xs text-red-600">{errorMsg}</p>}
          <button
            type="submit"
            disabled={saving || questionPrompt.trim().length < 3 || answerText.trim().length < 5}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
            Save & Index Insight
          </button>
        </form>
      </section>

      <section className="space-y-3">
        {insights.map((item) => (
          <div key={item.id} className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                  {item.category}
                </span>
                <h3 className="mt-1.5 text-sm font-semibold text-slate-900">
                  {item.question_prompt}
                </h3>
                <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
                  {item.answer_text}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void handleDelete(item.id)}
                className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                aria-label="Delete insight"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}
