"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { AlertCircle, BarChart3, Clock, Eye, Zap } from "lucide-react";

import type { CandidateAnalyticsResponse, CitationInfo } from "@/lib/types";

const RagChatPanel = dynamic(
  () => import("@/components/RagChatPanel").then((m) => m.RagChatPanel),
  {
    loading: () => (
      <div className="flex min-h-[420px] flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5">
        <div className="space-y-3">
          <div className="h-5 w-40 animate-pulse rounded bg-[var(--surface-mid)]" />
          <div className="h-3 w-60 animate-pulse rounded bg-[var(--surface-low)]" />
        </div>
        <div className="h-10 w-full animate-pulse rounded-full bg-[var(--surface-low)]" />
      </div>
    ),
  },
);

const CitationDrawer = dynamic(
  () => import("@/components/CitationDrawer").then((m) => m.CitationDrawer),
  { ssr: false },
);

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
          <div className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5">
            <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--soft)]">
              <span>Profile Views</span>
              <Eye className="h-4 w-4 text-[var(--accent-gold-ink)]" />
            </div>
            <div className="mt-2.5 font-mono text-2xl font-semibold tabular-nums text-[var(--ink)]">
              {analytics?.profile_views ?? 0}
            </div>
          </div>

          <div className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5">
            <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--soft)]">
              <span>Cache Hit Rate</span>
              <Zap className="h-4 w-4 text-[var(--accent-gold-ink)]" />
            </div>
            <div className="mt-2.5 font-mono text-2xl font-semibold tabular-nums text-[var(--ink)]">
              {analytics ? `${Math.round(analytics.cache_hit_rate * 100)}%` : "0%"}
            </div>
          </div>

          <div className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5">
            <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--soft)]">
              <span>p50 / p95 Latency</span>
              <Clock className="h-4 w-4 text-[var(--accent-gold-ink)]" />
            </div>
            <div className="mt-2.5 font-mono text-lg font-semibold tabular-nums text-[var(--ink)]">
              {analytics?.p50_latency_ms != null
                ? `${Math.round(analytics.p50_latency_ms)} / ${Math.round(
                    analytics.p95_latency_ms ?? analytics.p50_latency_ms,
                  )} ms`
                : "—"}
            </div>
          </div>

          <div className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5">
            <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--soft)]">
              <span>Queries / JD Runs</span>
              <BarChart3 className="h-4 w-4 text-[var(--accent-gold-ink)]" />
            </div>
            <div className="mt-2.5 font-mono text-2xl font-semibold tabular-nums text-[var(--ink)]">
              {analytics?.total_chat_queries ?? 0}{" "}
              <span className="text-sm font-normal text-[var(--soft)]">
                / {analytics?.jd_analyses ?? 0}
              </span>
            </div>
          </div>
        </div>

        {/* Unanswered Gap Queries */}
        <section className="rounded-2xl border border-[color-mix(in_srgb,var(--warn-ink)_28%,transparent)] border-l-4 border-l-[var(--warn-ink)] bg-[color-mix(in_srgb,var(--warn-ink)_7%,var(--card))] p-6">
          <h2 className="flex items-center gap-2 font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
            <AlertCircle className="h-4 w-4 shrink-0 text-[var(--warn-ink)]" />
            Unanswered Gap Queries
            <span className="font-mono text-xs text-[var(--soft)]">
              ({analytics?.refusal_count ?? 0} total refusals)
            </span>
          </h2>
          <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
            Questions recruiters asked that triggered grounded refusals—add Career Insights or docs
            to cover these evidence gaps.
          </p>
          {analytics && analytics.unanswered_queries.length > 0 ? (
            <ul className="mt-4 space-y-2">
              {analytics.unanswered_queries.map((gap) => (
                <li
                  key={gap.query_text}
                  className="flex items-center justify-between gap-3 rounded-xl border border-[color-mix(in_srgb,var(--warn-ink)_24%,transparent)] bg-[var(--paper)] px-4 py-2.5 text-xs"
                >
                  <span className="font-medium text-[var(--ink)]">{gap.query_text}</span>
                  <span className="shrink-0 rounded-full bg-[color-mix(in_srgb,var(--warn-ink)_14%,transparent)] px-2.5 py-0.5 font-mono font-medium tabular-nums text-[var(--warn-ink)]">
                    {gap.count}x
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-xs text-[var(--soft)]">No unanswered recruiter queries yet.</p>
          )}
        </section>

        {/* Top Recruiter Questions */}
        <section className="overflow-hidden rounded-2xl border border-[var(--rule)] bg-[var(--card)]">
          <div className="border-b border-[var(--rule)] bg-[var(--surface-low)] px-6 py-4">
            <h2 className="font-serif text-xl font-normal tracking-[-0.015em] text-[var(--ink)]">
              Top Recruiter Questions
            </h2>
          </div>
          <div className="p-6">
            {analytics && analytics.top_queries.length > 0 ? (
              <ul className="divide-y divide-[var(--rule)]">
                {analytics.top_queries.map((q) => (
                  <li
                    key={q.query_text}
                    className="flex items-center justify-between gap-3 py-3 text-xs first:pt-0 last:pb-0"
                  >
                    <span className="font-medium text-[var(--ink)]">{q.query_text}</span>
                    <span className="shrink-0 font-mono tabular-nums text-[var(--soft)]">
                      {q.count}x ({q.answered_count} answered)
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-[var(--soft)]">No recruiter questions recorded yet.</p>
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

      {inspectedCitation ? (
        <CitationDrawer
          citation={inspectedCitation}
          onClose={() => setInspectedCitation(null)}
        />
      ) : null}
    </div>
  );
}
