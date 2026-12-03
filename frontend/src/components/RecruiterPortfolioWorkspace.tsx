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
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-6 py-3.5">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900"
            >
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              ProofFolio
            </Link>
            <span className="text-slate-300">/</span>
            <span className="font-mono text-xs text-slate-600">/u/{portfolio.slug}</span>
          </div>

          <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 p-1">
            <button
              type="button"
              onClick={() => setActiveTab("portfolio")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "portfolio"
                  ? "bg-white text-slate-900 shadow-xs ring-1 ring-slate-200"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Briefcase className="h-3.5 w-3.5" />
              Portfolio & Chat
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("jd_fit")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                activeTab === "jd_fit"
                  ? "bg-white text-slate-900 shadow-xs ring-1 ring-slate-200"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <FileSearch className="h-3.5 w-3.5" />
              JD Fit & Gap Matrix
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        {activeTab === "portfolio" ? (
          <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_400px] lg:items-start">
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
          <div className="mx-auto max-w-4xl">
            <JdFitPanel
              slug={portfolio.slug}
              onInspectCitation={(label, data) => setInspectedCitation({ label, data })}
            />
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
