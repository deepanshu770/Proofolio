"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { BarChart3, Database, ExternalLink, FileText, Loader2, MessageSquareText, ShieldCheck, UserCheck } from "lucide-react";

import { InsightsStudioTab } from "@/components/dashboard/InsightsStudioTab";
import { ProfileEditorTab } from "@/components/dashboard/ProfileEditorTab";
import { SandboxAnalyticsTab } from "@/components/dashboard/SandboxAnalyticsTab";
import { SourcesManagerTab } from "@/components/dashboard/SourcesManagerTab";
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

export function DashboardWorkspace({ username }: DashboardWorkspaceProps) {
  const [activeTab, setActiveTab] = useState<TabId>("profile");
  const [me, setMe] = useState<CandidateMeResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentResponse[]>([]);
  const [insights, setInsights] = useState<CareerInsightResponse[]>([]);
  const [analytics, setAnalytics] = useState<CandidateAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [meRes, docsRes, insRes, anaRes] = await Promise.all([
        fetch("/api/backend/candidate/me", { cache: "no-store" }),
        fetch("/api/backend/candidate/documents", { cache: "no-store" }),
        fetch("/api/backend/candidate/insights", { cache: "no-store" }),
        fetch("/api/backend/candidate/analytics", { cache: "no-store" }),
      ]);
      if (!meRes.ok) {
        throw new Error(`Unable to load candidate profile (${meRes.status})`);
      }
      setMe((await meRes.json()) as CandidateMeResponse);
      if (docsRes.ok) setDocuments((await docsRes.json()) as DocumentResponse[]);
      if (insRes.ok) setInsights((await insRes.json()) as CareerInsightResponse[]);
      if (anaRes.ok) setAnalytics((await anaRes.json()) as CandidateAnalyticsResponse);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load dashboard data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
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
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
          <div className="flex items-center gap-3">
            <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-semibold">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              ProofFolio
            </Link>
            <span className="text-slate-300">/</span>
            <span className="text-xs font-medium text-slate-600">
              Candidate Workspace ({me?.github_username || username})
            </span>
          </div>

          {me && (
            <div className="flex items-center gap-3 text-xs">
              <span
                className={`rounded-full px-2.5 py-0.5 font-medium ${
                  me.is_published
                    ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                    : "bg-slate-100 text-slate-600"
                }`}
              >
                {me.is_published ? "Published" : "Draft"}
              </span>
              <span className="font-mono text-slate-400">index v{me.index_version}</span>
              <a
                href={`/u/${me.slug}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-slate-700 hover:text-slate-950"
              >
                /u/{me.slug}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          )}
        </div>

        <div className="mx-auto flex max-w-6xl gap-1 px-6">
          {[
            { id: "profile" as const, label: "Profile & Publish", icon: UserCheck },
            { id: "sources" as const, label: "Knowledge Sources", icon: Database },
            { id: "insights" as const, label: "Career Insights", icon: MessageSquareText },
            { id: "sandbox" as const, label: "Sandbox & Analytics", icon: BarChart3 },
          ].map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-medium transition ${
                  activeTab === tab.id
                    ? "border-slate-900 text-slate-900"
                    : "border-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        {loading ? (
          <div className="flex items-center justify-center py-20 text-sm text-slate-500">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Loading your workspace...
          </div>
        ) : errorMsg || !me ? (
          <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
            <FileText className="mb-2 h-5 w-5" />
            {errorMsg || "Unable to load workspace."}
          </div>
        ) : (
          <>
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
  );
}
