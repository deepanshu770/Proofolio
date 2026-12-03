"use client";

import { useState } from "react";
import { AlertCircle, BarChart3, Clock, Eye, Zap } from "lucide-react";

import { CitationDrawer } from "@/components/CitationDrawer";
import { RagChatPanel } from "@/components/RagChatPanel";
import type { CandidateAnalyticsResponse, CitationInfo } from "@/lib/types";

interface SandboxAnalyticsTabProps {
  analytics: CandidateAnalyticsResponse | null;
}

const SANDBOX_PROMPTS = [
  "Summarize my strongest distributed systems and AI work.",
  "What measurable impact appears in my indexed experience?",
  "Test a question I haven't documented yet (e.g., COBOL mainframes).",
];

export function SandboxAnalyticsTab({ analytics }: SandboxAnalyticsTabProps) {
  const [inspectedCitation, setInspectedCitation] = useState<{
    label: string;
    data: CitationInfo;
  } | null>(null);

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Profile Views</span>
              <Eye className="h-4 w-4 text-slate-400" />
            </div>
            <div className="mt-2 text-2xl font-semibold text-slate-950">
              {analytics?.profile_views ?? 0}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Cache Hit Rate</span>
              <Zap className="h-4 w-4 text-slate-400" />
            </div>
            <div className="mt-2 text-2xl font-semibold text-slate-950">
              {analytics ? `${Math.round(analytics.cache_hit_rate * 100)}%` : "0%"}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>p50 / p95 Latency</span>
              <Clock className="h-4 w-4 text-slate-400" />
            </div>
            <div className="mt-2 text-lg font-semibold text-slate-950">
              {analytics?.p50_latency_ms != null
                ? `${Math.round(analytics.p50_latency_ms)} / ${Math.round(
                    analytics.p95_latency_ms ?? analytics.p50_latency_ms,
                  )} ms`
                : "—"}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Queries / JD Runs</span>
              <BarChart3 className="h-4 w-4 text-slate-400" />
            </div>
            <div className="mt-2 text-2xl font-semibold text-slate-950">
              {analytics?.total_chat_queries ?? 0}{" "}
              <span className="text-sm font-normal text-slate-400">
                / {analytics?.jd_analyses ?? 0}
              </span>
            </div>
          </div>
        </div>

        {/* Unanswered Gap Queries */}
        <section className="rounded-xl border border-amber-200 bg-amber-50/40 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <AlertCircle className="h-4 w-4 text-amber-600" />
            Unanswered Gap Queries ({analytics?.refusal_count ?? 0} total refusals)
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Questions recruiters asked that triggered grounded refusals—add Career Insights or docs
            to cover these gaps.
          </p>
          {analytics && analytics.unanswered_queries.length > 0 ? (
            <ul className="mt-3 space-y-2">
              {analytics.unanswered_queries.map((gap) => (
                <li
                  key={gap.query_text}
                  className="flex items-center justify-between rounded-lg border border-amber-200 bg-white px-3 py-2 text-xs"
                >
                  <span className="font-medium text-slate-900">{gap.query_text}</span>
                  <span className="font-mono text-amber-700">{gap.count}x</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-xs text-slate-500">No unanswered recruiter queries yet.</p>
          )}
        </section>

        {/* Top Recruiter Questions */}
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">Top Recruiter Questions</h2>
          {analytics && analytics.top_queries.length > 0 ? (
            <ul className="mt-3 divide-y divide-slate-100">
              {analytics.top_queries.map((q) => (
                <li key={q.query_text} className="flex items-center justify-between py-2.5 text-xs">
                  <span className="text-slate-800">{q.query_text}</span>
                  <span className="font-mono text-slate-500">
                    {q.count}x ({q.answered_count} answered)
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-xs text-slate-500">No recruiter questions recorded yet.</p>
          )}
        </section>
      </div>

      {/* Private Sandbox Chat (works even in Draft mode) */}
      <div className="lg:sticky lg:top-6">
        <RagChatPanel
          endpointUrl="/api/backend/candidate/sandbox/chat"
          starterPrompts={SANDBOX_PROMPTS}
          title="Draft Sandbox Chat"
          subtitle="Private RAG tester (works even while unpublished; excluded from analytics)."
          onInspectCitation={(label, data) => setInspectedCitation({ label, data })}
        />
      </div>

      <CitationDrawer
        citation={inspectedCitation}
        onClose={() => setInspectedCitation(null)}
      />
    </div>
  );
}
