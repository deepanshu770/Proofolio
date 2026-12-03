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
        {/* KPI Telemetry Row */}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-4">
            <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-wider text-ledger-muted">
              <span>Profile Views</span>
              <Eye className="h-4 w-4 text-ledger-gold-ink" />
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-ledger-ink">
              {analytics?.profile_views ?? 0}
            </div>
          </div>

          <div className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-4">
            <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-wider text-ledger-muted">
              <span>Cache Hit Rate</span>
              <Zap className="h-4 w-4 text-ledger-gold-ink" />
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-ledger-ink">
              {analytics ? `${Math.round(analytics.cache_hit_rate * 100)}%` : "0%"}
            </div>
          </div>

          <div className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-4">
            <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-wider text-ledger-muted">
              <span>p50 / p95 Latency</span>
              <Clock className="h-4 w-4 text-ledger-gold-ink" />
            </div>
            <div className="mt-2 font-mono text-lg font-semibold tabular-nums text-ledger-ink">
              {analytics?.p50_latency_ms != null
                ? `${Math.round(analytics.p50_latency_ms)} / ${Math.round(
                    analytics.p95_latency_ms ?? analytics.p50_latency_ms,
                  )} ms`
                : "—"}
            </div>
          </div>

          <div className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-4">
            <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-wider text-ledger-muted">
              <span>Queries / JD Runs</span>
              <BarChart3 className="h-4 w-4 text-ledger-gold-ink" />
            </div>
            <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-ledger-ink">
              {analytics?.total_chat_queries ?? 0}{" "}
              <span className="text-sm font-normal text-ledger-muted">
                / {analytics?.jd_analyses ?? 0}
              </span>
            </div>
          </div>
        </div>

        {/* Unanswered Gap Queries */}
        <section className="rounded-lg border border-ledger-warn/30 border-l-4 border-l-ledger-warn bg-ledger-warn/10 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-ledger-ink">
            <AlertCircle className="h-4 w-4 text-ledger-warn" />
            Unanswered Gap Queries ({analytics?.refusal_count ?? 0} total refusals)
          </div>
          <p className="mt-1 text-xs leading-relaxed text-ledger-muted">
            Questions recruiters asked that triggered grounded refusals—add Career Insights or docs
            to cover these evidence gaps.
          </p>
          {analytics && analytics.unanswered_queries.length > 0 ? (
            <ul className="mt-3 space-y-2">
              {analytics.unanswered_queries.map((gap) => (
                <li
                  key={gap.query_text}
                  className="flex items-center justify-between rounded-lg border border-ledger-warn/25 bg-ledger-surface px-3.5 py-2 text-xs"
                >
                  <span className="font-medium text-ledger-ink">{gap.query_text}</span>
                  <span className="rounded bg-ledger-warn/15 px-2 py-0.5 font-mono font-semibold tabular-nums text-ledger-warn">
                    {gap.count}x
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-xs text-ledger-muted">No unanswered recruiter queries yet.</p>
          )}
        </section>

        {/* Top Recruiter Questions */}
        <section className="overflow-hidden rounded-lg border border-ledger-ink/12 bg-ledger-surface">
          <div className="border-b border-ledger-ink/10 bg-ledger-low px-5 py-3">
            <h2 className="font-mono text-xs font-semibold uppercase tracking-wider text-ledger-ink">
              Top Recruiter Questions
            </h2>
          </div>
          <div className="p-5">
            {analytics && analytics.top_queries.length > 0 ? (
              <ul className="divide-y divide-ledger-ink/8">
                {analytics.top_queries.map((q) => (
                  <li key={q.query_text} className="flex items-center justify-between py-2.5 text-xs">
                    <span className="font-medium text-ledger-ink">{q.query_text}</span>
                    <span className="font-mono tabular-nums text-ledger-muted">
                      {q.count}x ({q.answered_count} answered)
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-ledger-muted">No recruiter questions recorded yet.</p>
            )}
          </div>
        </section>
      </div>

      {/* Private Sandbox Chat (works even in Draft mode) */}
      <div className="lg:sticky lg:top-20">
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
