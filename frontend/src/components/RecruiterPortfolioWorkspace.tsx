"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Briefcase, FileSearch, ShieldCheck } from "lucide-react";

import { CitationDrawer } from "@/components/CitationDrawer";
import { JdFitPanel } from "@/components/JdFitPanel";
import { PortfolioContent } from "@/components/PortfolioContent";
import { RagChatPanel } from "@/components/RagChatPanel";
import { getPublicApiBaseUrl } from "@/lib/sse";
import type { CitationInfo, PublicPortfolioResponse } from "@/lib/types";

interface RecruiterPortfolioWorkspaceProps {
  portfolio: PublicPortfolioResponse;
}

export function RecruiterPortfolioWorkspace({ portfolio }: RecruiterPortfolioWorkspaceProps) {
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

  return (
    <div className="min-h-screen bg-ledger-canvas text-ledger-ink">
      <header className="sticky top-0 z-30 border-b border-ledger-ink/10 bg-ledger-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-6 py-3.5">
          <div className="flex flex-wrap items-center gap-3">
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
            <span className="rounded border border-ledger-ink/12 bg-ledger-low px-2 py-0.5 font-mono text-xs text-ledger-muted">
              /u/{portfolio.slug}
            </span>
            <span className="hidden items-center gap-1 rounded-full border border-ledger-ink/15 bg-ledger-verified px-2.5 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-ledger-verified-ink sm:inline-flex">
              Verified RAG Evidence
            </span>
          </div>

          <div className="flex items-center gap-1 rounded-lg border border-ledger-ink/12 bg-ledger-low p-1">
            <button
              type="button"
              onClick={() => setActiveTab("portfolio")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === "portfolio"
                  ? "bg-ledger-gold text-ledger-ink shadow-xs"
                  : "text-ledger-muted hover:text-ledger-ink"
              }`}
            >
              <Briefcase className="h-3.5 w-3.5" />
              Portfolio & Chat
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("jd_fit")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === "jd_fit"
                  ? "bg-ledger-gold text-ledger-ink shadow-xs"
                  : "text-ledger-muted hover:text-ledger-ink"
              }`}
            >
              <FileSearch className="h-3.5 w-3.5" />
              JD Fit & Gap Matrix
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">
        {activeTab === "portfolio" ? (
          <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_420px] lg:items-start">
            <PortfolioContent portfolio={portfolio} />

            <div className="lg:sticky lg:top-20">
              <RagChatPanel
                endpointUrl={chatEndpoint}
                starterPrompts={portfolio.starter_prompts}
                onInspectCitation={(label, data) => setInspectedCitation({ label, data })}
              />
            </div>
          </div>
        ) : (
          <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_420px] lg:items-start">
            <JdFitPanel
              slug={portfolio.slug}
              onInspectCitation={(label, data) => setInspectedCitation({ label, data })}
            />

            <div className="lg:sticky lg:top-20">
              <RagChatPanel
                endpointUrl={chatEndpoint}
                starterPrompts={portfolio.starter_prompts}
                onInspectCitation={(label, data) => setInspectedCitation({ label, data })}
              />
            </div>
          </div>
        )}
      </main>

      <CitationDrawer
        citation={inspectedCitation}
        onClose={() => setInspectedCitation(null)}
      />
    </div>
  );
}
