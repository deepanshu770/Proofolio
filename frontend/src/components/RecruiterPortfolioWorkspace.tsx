"use client";

import dynamic from "next/dynamic";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { Briefcase, FileSearch } from "lucide-react";

import { EditorialHeader } from "@/components/EditorialHeader";
import { getPublicApiBaseUrl } from "@/lib/sse";
import type { CitationInfo, PublicPortfolioResponse } from "@/lib/types";

const RagChatPanel = dynamic(
  () => import("@/components/RagChatPanel").then((m) => m.RagChatPanel),
  {
    loading: () => (
      <div className="flex min-h-[460px] flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5">
        <div className="space-y-3">
          <div className="h-5 w-48 animate-pulse rounded bg-[var(--surface-mid)]" />
          <div className="h-3 w-64 animate-pulse rounded bg-[var(--surface-low)]" />
          <div className="flex gap-1.5 pt-2">
            <div className="h-6 w-20 animate-pulse rounded-full bg-[var(--surface-low)]" />
            <div className="h-6 w-24 animate-pulse rounded-full bg-[var(--surface-low)]" />
          </div>
        </div>
        <div className="h-10 w-full animate-pulse rounded-full bg-[var(--surface-low)]" />
      </div>
    ),
  },
);

const JdFitPanel = dynamic(
  () => import("@/components/JdFitPanel").then((m) => m.JdFitPanel),
  {
    loading: () => (
      <div className="space-y-4 rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
        <div className="h-4 w-40 animate-pulse rounded bg-[var(--surface-low)]" />
        <div className="h-7 w-72 animate-pulse rounded bg-[var(--surface-mid)]" />
        <div className="h-36 w-full animate-pulse rounded-xl bg-[var(--surface-low)]" />
      </div>
    ),
  },
);

const CitationDrawer = dynamic(
  () => import("@/components/CitationDrawer").then((m) => m.CitationDrawer),
  { ssr: false },
);

interface RecruiterPortfolioWorkspaceProps {
  portfolio: PublicPortfolioResponse;
  portfolioContent: ReactNode;
  footer?: ReactNode;
}

export function RecruiterPortfolioWorkspace({
  portfolio,
  portfolioContent,
  footer,
}: RecruiterPortfolioWorkspaceProps) {
  const tabStorageKey = `prooffolio:tab:${portfolio.slug}`;
  const [activeTab, setActiveTab] = useState<"portfolio" | "jd_fit">("portfolio");
  const [tabHydrated, setTabHydrated] = useState(false);
  const [inspectedCitation, setInspectedCitation] = useState<{
    label: string;
    data: CitationInfo;
  } | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        const saved = window.sessionStorage.getItem(tabStorageKey);
        if (saved === "portfolio" || saved === "jd_fit") {
          setActiveTab(saved);
        }
      } catch {
        // ignore storage access errors
      } finally {
        setTabHydrated(true);
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [tabStorageKey]);

  useEffect(() => {
    if (!tabHydrated) return;
    try {
      window.sessionStorage.setItem(tabStorageKey, activeTab);
    } catch {
      // ignore storage write errors
    }
  }, [activeTab, tabHydrated, tabStorageKey]);

  const chatEndpoint = `${getPublicApiBaseUrl()}/api/public/u/${encodeURIComponent(portfolio.slug)}/chat`;

  const renderSegmentedTabs = (fullWidth = false) => (
    <div
      role="tablist"
      aria-label="Workspace view"
      className={`inline-flex items-center gap-0.5 rounded-full border border-[var(--rule)] bg-[var(--surface-low)] p-0.5 ${
        fullWidth ? "w-full" : ""
      }`}
    >
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === "portfolio"}
        onClick={() => setActiveTab("portfolio")}
        className={`inline-flex items-center justify-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium whitespace-nowrap transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
          fullWidth ? "flex-1" : ""
        } ${
          activeTab === "portfolio"
            ? "bg-[var(--card)] text-[var(--ink)] shadow-[inset_0_0_0_1px_var(--rule)]"
            : "text-[var(--soft)] hover:text-[var(--ink)]"
        }`}
      >
        <Briefcase className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        Portfolio &amp; Chat
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={activeTab === "jd_fit"}
        onClick={() => setActiveTab("jd_fit")}
        className={`inline-flex items-center justify-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium whitespace-nowrap transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
          fullWidth ? "flex-1" : ""
        } ${
          activeTab === "jd_fit"
            ? "bg-[var(--card)] text-[var(--ink)] shadow-[inset_0_0_0_1px_var(--rule)]"
            : "text-[var(--soft)] hover:text-[var(--ink)]"
        }`}
      >
        <FileSearch className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        JD Fit &amp; Gap Matrix
      </button>
    </div>
  );

  return (
    <div className="flex min-h-screen flex-col bg-[var(--paper)] text-[var(--ink)]">
      <EditorialHeader
        maxWidth="workspace"
        themeControl="surfaces"
        breadcrumb={
          <div className="flex items-center gap-2">
            <span className="truncate rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-0.5 font-mono text-xs text-[var(--soft)]">
              /u/{portfolio.slug}
            </span>
            <span className="hidden items-center rounded-full border border-[var(--rule)] bg-[var(--verified-bg)] px-2.5 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.06em] text-[var(--verified-ink)] lg:inline-flex">
              Verified RAG Evidence
            </span>
          </div>
        }
        centerSlot={renderSegmentedTabs(false)}
        subBar={<div className="py-2 md:hidden">{renderSegmentedTabs(true)}</div>}
      />

      <div className="hatch relative flex-1">
        <main className="relative z-10 mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:py-10">
          <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_420px] lg:items-start">
            {activeTab === "portfolio" ? (
              portfolioContent
            ) : (
              <JdFitPanel
                slug={portfolio.slug}
                onInspectCitation={(label, data) => setInspectedCitation({ label, data })}
              />
            )}

            <div className="lg:sticky lg:top-20">
              <RagChatPanel
                endpointUrl={chatEndpoint}
                starterPrompts={portfolio.starter_prompts}
                onInspectCitation={(label, data) => setInspectedCitation({ label, data })}
              />
            </div>
          </div>
        </main>
      </div>

      {footer}

      {inspectedCitation ? (
        <CitationDrawer
          citation={inspectedCitation}
          onClose={() => setInspectedCitation(null)}
        />
      ) : null}
    </div>
  );
}
