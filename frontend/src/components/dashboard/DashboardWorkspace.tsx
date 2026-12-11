"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  BarChart3,
  Database,
  ExternalLink,
  FileText,
  Loader2,
  MessageSquareText,
  RotateCcw,
  ShieldCheck,
  UserCheck,
} from "lucide-react";

import { InsightsStudioTab } from "@/components/dashboard/InsightsStudioTab";
import { ProfileEditorTab } from "@/components/dashboard/ProfileEditorTab";
import { SandboxAnalyticsTab } from "@/components/dashboard/SandboxAnalyticsTab";
import { SourcesManagerTab } from "@/components/dashboard/SourcesManagerTab";
import { fetchJson, getErrorMessage, isAbortError } from "@/lib/api-error";
import type {
  CandidateAnalyticsResponse,
  CandidateMeResponse,
  CareerInsightResponse,
  DocumentResponse,
} from "@/lib/types";

interface DashboardWorkspaceProps {
  username: string;
}

type TabId = "profile" | "sources" | "insights" | "sandbox";

const NAV_ITEMS: { id: TabId; label: string; icon: typeof UserCheck }[] = [
  { id: "profile", label: "Profile & Publish", icon: UserCheck },
  { id: "sources", label: "Knowledge Sources", icon: Database },
  { id: "insights", label: "Career Insights", icon: MessageSquareText },
  { id: "sandbox", label: "Sandbox & Analytics", icon: BarChart3 },
];

export function DashboardWorkspace({ username }: DashboardWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<TabId>("profile");
  const [me, setMe] = useState<CandidateMeResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentResponse[]>([]);
  const [insights, setInsights] = useState<CareerInsightResponse[]>([]);
  const [analytics, setAnalytics] = useState<CandidateAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [partialWarning, setPartialWarning] = useState<string | null>(null);
  const inFlightRef = useRef(false);

  const loadAll = useCallback(async (signal?: AbortSignal) => {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    try {
      const meData = await fetchJson<CandidateMeResponse>("/api/backend/candidate/me", {
        cache: "no-store",
        signal,
        fallbackError: "Unable to load candidate profile.",
      });
      setMe(meData);
      setErrorMsg(null);

      const [docsResult, insResult, anaResult] = await Promise.allSettled([
        fetchJson<DocumentResponse[]>("/api/backend/candidate/documents", {
          cache: "no-store",
          signal,
          fallbackError: "Unable to load documents.",
        }),
        fetchJson<CareerInsightResponse[]>("/api/backend/candidate/insights", {
          cache: "no-store",
          signal,
          fallbackError: "Unable to load career insights.",
        }),
        fetchJson<CandidateAnalyticsResponse>("/api/backend/candidate/analytics", {
          cache: "no-store",
          signal,
          fallbackError: "Unable to load analytics.",
        }),
      ]);

      const failedSections: string[] = [];
      if (docsResult.status === "fulfilled") {
        setDocuments(docsResult.value);
      } else if (!isAbortError(docsResult.reason)) {
        failedSections.push("documents");
      }
      if (insResult.status === "fulfilled") {
        setInsights(insResult.value);
      } else if (!isAbortError(insResult.reason)) {
        failedSections.push("insights");
      }
      if (anaResult.status === "fulfilled") {
        setAnalytics(anaResult.value);
      } else if (!isAbortError(anaResult.reason)) {
        failedSections.push("analytics");
      }

      setPartialWarning(
        failedSections.length > 0
          ? `Some workspace sections failed to refresh (${failedSections.join(", ")}).`
          : null,
      );
    } catch (err) {
      if (!isAbortError(err)) {
        setErrorMsg(getErrorMessage(err, "Failed to load dashboard data."));
      }
    } finally {
      inFlightRef.current = false;
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadAll(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadAll]);

  // Poll while any document is queued or parsing
  useEffect(() => {
    const hasPending = documents.some((d) => d.status === "queued" || d.status === "parsing");
    if (!hasPending) return;
    const timer = setInterval(() => {
      void loadAll();
    }, 2500);
    return () => clearInterval(timer);
  }, [documents, loadAll]);

  const projectNames = (me?.profile_json?.projects ?? [])
    .map((p) => p.name)
    .filter(Boolean);

  return (
    <div className="min-h-screen bg-ledger-canvas text-ledger-ink">
      {/* Slim Top Mobile/Header Bar */}
      <header className="sticky top-0 z-30 border-b border-ledger-ink/10 bg-ledger-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex items-center gap-2 text-sm font-semibold tracking-tight text-ledger-ink"
            >
              <span className="flex h-6 w-6 items-center justify-center rounded border border-ledger-ink/15 bg-ledger-gold text-ledger-ink">
                <ShieldCheck className="h-3.5 w-3.5" />
              </span>
              ProofFolio
            </Link>
            <span className="text-ledger-outline">/</span>
            <span className="font-mono text-xs text-ledger-muted">
              @{me?.github_username || username}
            </span>
          </div>

          {me && (
            <div className="flex items-center gap-3 text-xs">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium ${
                  me.is_published
                    ? "border-ledger-ink/15 bg-ledger-verified text-ledger-verified-ink"
                    : "border-ledger-ink/12 bg-ledger-low text-ledger-muted"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    me.is_published ? "bg-ledger-verified-ink" : "bg-ledger-muted"
                  }`}
                />
                {me.is_published ? "Published" : "Draft"}
              </span>
              <span className="rounded border border-ledger-ink/10 bg-ledger-low px-2 py-0.5 font-mono text-[11px] tabular-nums text-ledger-muted">
                index v{me.index_version}
              </span>
              <a
                href={`/u/${me.slug}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-md border border-ledger-ink/15 bg-ledger-surface px-2.5 py-1 font-mono text-xs font-medium text-ledger-ink transition hover:bg-ledger-low"
              >
                /u/{me.slug}
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          )}
        </div>

        {/* Mobile Tab Switcher */}
        <div className="flex gap-1 overflow-x-auto border-t border-ledger-ink/8 px-6 py-2 lg:hidden">
          {NAV_ITEMS.map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === tab.id
                    ? "bg-ledger-gold text-ledger-ink"
                    : "text-ledger-muted hover:bg-ledger-low hover:text-ledger-ink"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-8 px-6 py-8 lg:grid-cols-[240px_minmax(0,1fr)] lg:items-start">
        {/* Desktop Left Navigation Rail */}
        <aside className="hidden lg:sticky lg:top-20 lg:flex lg:flex-col lg:gap-4">
          <nav className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-2">
            <div className="px-2.5 py-1.5 font-mono text-[10px] font-medium uppercase tracking-wider text-ledger-muted">
              Candidate Studio
            </div>
            <div className="mt-1 space-y-1">
              {NAV_ITEMS.map((tab) => {
                const Icon = tab.icon;
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-left text-xs font-semibold transition ${
                      isActive
                        ? "bg-ledger-gold text-ledger-ink"
                        : "text-ledger-muted hover:bg-ledger-low hover:text-ledger-ink"
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>
          </nav>

          {me && (
            <div className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-4">
              <div className="font-mono text-[10px] font-medium uppercase tracking-wider text-ledger-muted">
                Live Portfolio Endpoint
              </div>
              <div className="mt-1.5 truncate font-mono text-xs font-semibold text-ledger-ink">
                /u/{me.slug}
              </div>
              <div className="mt-2 flex items-center justify-between text-[11px] text-ledger-muted">
                <span>Indexed Docs</span>
                <span className="font-mono font-semibold tabular-nums text-ledger-ink">
                  {documents.length}
                </span>
              </div>
              <div className="mt-1 flex items-center justify-between text-[11px] text-ledger-muted">
                <span>Career Insights</span>
                <span className="font-mono font-semibold tabular-nums text-ledger-ink">
                  {insights.length}
                </span>
              </div>
              <a
                href={`/u/${me.slug}`}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-md border border-ledger-ink/15 bg-ledger-low px-3 py-1.5 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-mid"
              >
                Open Public Portfolio
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          )}
        </aside>

        {/* Main Workspace */}
        <main className="min-w-0">
          {loading ? (
            <div className="flex items-center justify-center rounded-lg border border-ledger-ink/12 bg-ledger-surface py-20 font-mono text-xs text-ledger-muted">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Loading your workspace...
            </div>
          ) : errorMsg || !me ? (
            <div
              role="alert"
              className="rounded-lg border border-ledger-error/25 bg-ledger-error-bg p-6 text-sm text-ledger-error-ink"
            >
              <FileText className="mb-2 h-5 w-5" />
              <p>{errorMsg || "Unable to load workspace."}</p>
              <button
                type="button"
                onClick={() => {
                  setLoading(true);
                  void loadAll();
                }}
                className="mt-4 inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-surface px-3 py-1.5 text-xs font-semibold text-ledger-ink hover:bg-ledger-low"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Retry
              </button>
            </div>
          ) : (
            <>
              {partialWarning && (
                <div
                  role="alert"
                  className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-ledger-warn/30 bg-ledger-warn/10 px-4 py-2.5 text-xs text-ledger-ink"
                >
                  <span>{partialWarning}</span>
                  <button
                    type="button"
                    onClick={() => void loadAll()}
                    className="inline-flex shrink-0 items-center gap-1 font-semibold underline"
                  >
                    <RotateCcw className="h-3 w-3" />
                    Retry
                  </button>
                </div>
              )}
              {activeTab === "profile" && (
                <ProfileEditorTab me={me} onUpdated={(updated) => setMe(updated)} />
              )}
              {activeTab === "sources" && (
                <SourcesManagerTab
                  documents={documents}
                  projectNames={projectNames}
                  onRefresh={loadAll}
                />
              )}
              {activeTab === "insights" && (
                <InsightsStudioTab insights={insights} onRefresh={loadAll} />
              )}
              {activeTab === "sandbox" && <SandboxAnalyticsTab analytics={analytics} />}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
