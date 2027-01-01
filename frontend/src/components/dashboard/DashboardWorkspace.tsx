"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  BarChart3,
  Database,
  ExternalLink,
  FileText,
  Loader2,
  MessageSquareText,
  RotateCcw,
  UserCheck,
} from "lucide-react";

import { BackendUnavailableView } from "@/components/BackendUnavailableView";
import { EditorialHeader } from "@/components/EditorialHeader";
import { LogoutButton } from "@/components/LogoutButton";
import { fetchJson, getErrorMessage, isAbortError } from "@/lib/api-error";
import { isBackendUnavailableError } from "@/lib/backend";
import type {
  CandidateAnalyticsResponse,
  CandidateMeResponse,
  CareerInsightResponse,
  DocumentResponse,
} from "@/lib/types";

export type DashboardTabId = "profile" | "sources" | "insights" | "sandbox";

function TabLoadingSkeleton({ label }: { label: string }) {
  return (
    <div className="flex items-center justify-center rounded-2xl border border-[var(--rule)] bg-[var(--card)] py-20 font-mono text-xs text-[var(--soft)]">
      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
      {label}
    </div>
  );
}

const ProfileEditorTab = dynamic(
  () =>
    import("@/components/dashboard/ProfileEditorTab").then(
      (m) => m.ProfileEditorTab,
    ),
  { loading: () => <TabLoadingSkeleton label="Loading profile editor..." /> },
);

const SourcesManagerTab = dynamic(
  () =>
    import("@/components/dashboard/SourcesManagerTab").then(
      (m) => m.SourcesManagerTab,
    ),
  { loading: () => <TabLoadingSkeleton label="Loading knowledge sources..." /> },
);

const InsightsStudioTab = dynamic(
  () =>
    import("@/components/dashboard/InsightsStudioTab").then(
      (m) => m.InsightsStudioTab,
    ),
  { loading: () => <TabLoadingSkeleton label="Loading career insights..." /> },
);

const SandboxAnalyticsTab = dynamic(
  () =>
    import("@/components/dashboard/SandboxAnalyticsTab").then(
      (m) => m.SandboxAnalyticsTab,
    ),
  { loading: () => <TabLoadingSkeleton label="Loading sandbox & analytics..." /> },
);

interface DashboardWorkspaceProps {
  username: string;
  initialTab?: DashboardTabId;
  isDevBypass?: boolean;
}

const NAV_ITEMS: { id: DashboardTabId; label: string; icon: typeof UserCheck }[] = [
  { id: "profile", label: "Profile & Publish", icon: UserCheck },
  { id: "sources", label: "Knowledge Sources", icon: Database },
  { id: "insights", label: "Career Insights", icon: MessageSquareText },
  { id: "sandbox", label: "Sandbox & Analytics", icon: BarChart3 },
];

export function DashboardWorkspace({
  username,
  initialTab = "profile",
  isDevBypass = false,
}: DashboardWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<DashboardTabId>(initialTab);
  const [me, setMe] = useState<CandidateMeResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentResponse[]>([]);
  const [insights, setInsights] = useState<CareerInsightResponse[]>([]);
  const [analytics, setAnalytics] = useState<CandidateAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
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
      setBackendUnavailable(false);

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
        setBackendUnavailable(isBackendUnavailableError(err));
        setErrorMsg(getErrorMessage(err, "Failed to load dashboard data."));
      }
    } finally {
      inFlightRef.current = false;
      setLoading(false);
    }
  }, []);

  const loadAnalytics = useCallback(async () => {
    try {
      const anaData = await fetchJson<CandidateAnalyticsResponse>("/api/backend/candidate/analytics", {
        cache: "no-store",
        fallbackError: "Unable to load analytics.",
      });
      setAnalytics(anaData);
    } catch {
      // ignore non-critical analytics refresh error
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

  useEffect(() => {
    if (activeTab !== "sandbox") return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      if (!cancelled) {
        void loadAnalytics();
      }
    }, 0);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [activeTab, loadAnalytics]);

  // Poll while any document is queued or parsing
  useEffect(() => {
    const hasPending = documents.some((d) => d.status === "queued" || d.status === "parsing");
    if (!hasPending) return;
    const timer = setInterval(() => {
      void loadAll();
    }, 2500);
    return () => clearInterval(timer);
  }, [documents, loadAll]);

  const handleSelectTab = (tabId: DashboardTabId) => {
    setActiveTab(tabId);
    const targetPath = tabId === "profile" ? "/dashboard" : `/dashboard/${tabId}`;
    if (typeof window !== "undefined" && window.location.pathname !== targetPath) {
      window.history.replaceState(null, "", targetPath);
    }
  };

  const projectNames = (me?.profile_json?.projects ?? [])
    .map((p) => p.name)
    .filter(Boolean);

  const headerRightSlot = (
    <>
      {me && (
        <>
          <span
            className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[11px] font-medium md:inline-flex ${
              me.is_published
                ? "border-[color-mix(in_srgb,var(--verified-ink)_25%,transparent)] bg-[var(--verified-bg)] text-[var(--verified-ink)]"
                : "border-[var(--rule)] bg-[var(--surface-low)] text-[var(--soft)]"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                me.is_published ? "bg-[var(--verified-ink)]" : "bg-[var(--soft)]"
              }`}
              aria-hidden="true"
            />
            {me.is_published ? "Published" : "Draft"}
          </span>
          <span className="hidden rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-1 font-mono text-[11px] tabular-nums text-[var(--soft)] sm:inline-flex">
            index v{me.index_version}
          </span>
          <a
            href={`/u/${me.slug}`}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-pill-line max-w-[96px] px-2.5 py-1.5 font-mono text-[11px] sm:max-w-[200px] sm:px-3"
          >
            <span className="truncate">/u/{me.slug}</span>
            <ExternalLink className="h-3 w-3 shrink-0" />
          </a>
        </>
      )}
      {isDevBypass ? (
        <span className="hidden rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-1 font-mono text-[10px] font-medium uppercase tracking-wider text-[var(--soft)] sm:inline-flex">
          Dev Auth Bypass
        </span>
      ) : (
        <LogoutButton className="px-2.5 py-1.5 text-xs sm:px-3" />
      )}
    </>
  );

  const mobileTabBar = (
    <div
      role="tablist"
      aria-label="Dashboard sections"
      className="flex gap-1.5 overflow-x-auto py-2 lg:hidden"
    >
      {NAV_ITEMS.map((tab) => {
        const Icon = tab.icon;
        const isActive = activeTab === tab.id;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => handleSelectTab(tab.id)}
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
              isActive
                ? "bg-[color-mix(in_srgb,var(--accent-gold)_25%,transparent)] text-[var(--ink)] ring-1 ring-inset ring-[color-mix(in_srgb,var(--accent-ochre)_40%,transparent)]"
                : "text-[var(--soft)] hover:bg-[var(--surface-low)] hover:text-[var(--ink)]"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {tab.label}
          </button>
        );
      })}
    </div>
  );

  if (backendUnavailable && !loading && !me) {
    return (
      <BackendUnavailableView
        currentPath="/dashboard"
        onRetry={() => {
          setBackendUnavailable(false);
          setLoading(true);
          void loadAll();
        }}
      />
    );
  }

  return (
    <div className="min-h-screen bg-[var(--paper)] text-[var(--ink)]">
      <EditorialHeader
        maxWidth="workspace"
        breadcrumb={
          <span className="font-mono text-xs text-[var(--soft)]">
            @{me?.github_username || username}
          </span>
        }
        rightSlot={headerRightSlot}
        subBar={mobileTabBar}
      />

      <div className="mx-auto grid max-w-7xl gap-8 px-4 py-8 sm:px-6 lg:grid-cols-[250px_minmax(0,1fr)] lg:items-start">
        {/* Desktop Left Navigation Rail */}
        <aside className="hidden lg:sticky lg:top-20 lg:flex lg:flex-col lg:gap-4">
          <nav
            aria-label="Candidate Studio"
            className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-2.5"
          >
            <div className="px-3 py-2 font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--soft)]">
              Candidate Studio
            </div>
            <div className="mt-0.5 space-y-1">
              {NAV_ITEMS.map((tab) => {
                const Icon = tab.icon;
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => handleSelectTab(tab.id)}
                    className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                      isActive
                        ? "bg-[color-mix(in_srgb,var(--accent-gold)_25%,transparent)] font-semibold text-[var(--ink)] ring-1 ring-inset ring-[color-mix(in_srgb,var(--accent-ochre)_35%,transparent)]"
                        : "font-medium text-[var(--soft)] hover:bg-[var(--surface-low)] hover:text-[var(--ink)]"
                    }`}
                  >
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive ? "text-[var(--accent-gold-ink)]" : ""
                      }`}
                    />
                    <span className="truncate">{tab.label}</span>
                    {isActive ? (
                      <span
                        className="ml-auto h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent-ochre)]"
                        aria-hidden="true"
                      />
                    ) : null}
                  </button>
                );
              })}
            </div>
          </nav>

          {me && (
            <div className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-4">
              <div className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--soft)]">
                Live Portfolio Endpoint
              </div>
              <div className="mt-2 truncate font-mono text-xs font-medium text-[var(--ink)]">
                /u/{me.slug}
              </div>
              <div className="mt-3 space-y-2 border-t border-[var(--rule)] pt-3">
                <div className="flex items-center justify-between text-xs text-[var(--soft)]">
                  <span>Indexed Docs</span>
                  <span className="font-mono font-medium tabular-nums text-[var(--ink)]">
                    {documents.length}
                  </span>
                </div>
                <div className="flex items-center justify-between text-xs text-[var(--soft)]">
                  <span>Career Insights</span>
                  <span className="font-mono font-medium tabular-nums text-[var(--ink)]">
                    {insights.length}
                  </span>
                </div>
              </div>
              <a
                href={`/u/${me.slug}`}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-pill-line mt-4 w-full px-3.5 py-2 text-xs"
              >
                Open Public Portfolio
                <ExternalLink className="h-3 w-3 shrink-0" />
              </a>
            </div>
          )}
        </aside>

        {/* Main Workspace */}
        <main className="min-w-0">
          {loading ? (
            <div className="flex items-center justify-center rounded-2xl border border-[var(--rule)] bg-[var(--card)] py-20 font-mono text-xs text-[var(--soft)]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Loading your workspace...
            </div>
          ) : errorMsg || !me ? (
            <div className="rounded-2xl border border-[color-mix(in_srgb,var(--error-ink)_25%,transparent)] bg-[var(--error-bg)] p-6 text-sm text-[var(--error-ink)]">
              <FileText className="mb-2 h-5 w-5" />
              <p>{errorMsg || "Unable to load workspace."}</p>
              <button
                type="button"
                onClick={() => {
                  setLoading(true);
                  void loadAll();
                }}
                className="btn-pill-line mt-4 px-3 py-1.5 text-xs"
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
                  className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-[color-mix(in_srgb,var(--warn-ink)_30%,transparent)] bg-[color-mix(in_srgb,var(--warn-ink)_10%,var(--card))] px-4 py-2.5 text-xs text-[var(--ink)]"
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
