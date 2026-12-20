"use client";

import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileCode2,
  FileText,
  FolderGit2,
  Lock,
  MessageSquareText,
  ScrollText,
  ShieldCheck,
  Sparkles,
  Target,
} from "lucide-react";

type StageMode = "chat" | "ledger" | "jd";

interface CitationRecord {
  key: string;
  label: string;
  sourceTitle: string;
  sourceType: "career_insight" | "architecture_doc" | "resume_pdf" | "github_readme";
  sectionLabel: string;
  pageNumber: number | null;
  chunkId: string;
  score: string;
  excerpt: string;
}

interface StarterQuery {
  id: string;
  prompt: string;
  status: "verified" | "refusal";
  statusLabel: string;
  answerParts: { text: string; citation?: string }[];
  citationKeys: string[];
}

const CITATIONS: Record<string, CitationRecord> = {
  C1: {
    key: "C1",
    label: "Career Insight",
    sourceTitle: "meridian-latency-rca.md",
    sourceType: "career_insight",
    sectionLabel: "Hardest Problem • HNSW Compaction",
    pageNumber: null,
    chunkId: "chk_8f2a4c11_m9",
    score: "0.94",
    excerpt:
      "At Meridian Cloud Systems, concurrent batch HNSW index updates on 42M chunks caused WAL amplification. Moving writes to partition-aligned staging tables with maintenance_work_mem=2GB and a Redis index_version counter kept reads lock-free at 34ms p95.",
  },
  C2: {
    key: "C2",
    label: "GitHub: vectorpulse",
    sourceTitle: "vectorpulse/ARCHITECTURE.md",
    sourceType: "architecture_doc",
    sectionLabel: "Hybrid Retrieval & RRF Weights",
    pageNumber: null,
    chunkId: "chk_29d1e074_v3",
    score: "0.91",
    excerpt:
      "Hybrid query execution runs pgvector cosine similarity (0.65 weight) in parallel with PostgreSQL tsvector BM25 ranking (0.35 weight). Top-30 candidates per branch merge via Reciprocal Rank Fusion (k=60) strictly scoped by WHERE candidate_id = $1.",
  },
  C3: {
    key: "C3",
    label: "Resume PDF",
    sourceTitle: "resume_2026.pdf",
    sourceType: "resume_pdf",
    sectionLabel: "Experience • Meridian Cloud Systems",
    pageNumber: 1,
    chunkId: "chk_55b70ac2_r1",
    score: "0.89",
    excerpt:
      "Staff Systems Engineer (2023–Present). Led multi-tenant RAG retrieval service across 120 enterprise workspaces; lowered p95 retrieval latency from 290ms to 34ms and enforced 100% citation-backed response verification.",
  },
};

const STARTER_QUERIES: StarterQuery[] = [
  {
    id: "latency",
    prompt: "How did she hold 34ms p95 latency?",
    status: "verified",
    statusLabel: "Verified • 2 chunks",
    answerParts: [
      {
        text: "Partitioned staging tables eliminated WAL spikes during HNSW updates. ",
      },
      { text: "", citation: "C1" },
      { text: " Rollout cut p95 latency from 290ms to 34ms. " },
      { text: "", citation: "C3" },
    ],
    citationKeys: ["C1", "C3"],
  },
  {
    id: "rrf",
    prompt: "Show pgvector + BM25 RRF fusion",
    status: "verified",
    statusLabel: "Verified • 1 chunk",
    answerParts: [
      {
        text: "Dense pgvector search merges with PostgreSQL BM25 via candidate_id-scoped RRF. ",
      },
      { text: "", citation: "C2" },
    ],
    citationKeys: ["C2"],
  },
  {
    id: "cobol",
    prompt: "Are there any COBOL claims?",
    status: "refusal",
    statusLabel: "Grounded refusal • 0 chunks",
    answerParts: [
      {
        text: "No verified evidence mentions COBOL across indexed candidate sources.",
      },
    ],
    citationKeys: [],
  },
];

const SOURCES = [
  { name: "resume_2026.pdf", chunks: 14, kind: "pdf" },
  { name: "vectorpulse/ARCHITECTURE.md", chunks: 9, kind: "code" },
  { name: "meridian-latency-rca.md", chunks: 6, kind: "doc" },
  { name: "career_insight: hardest_problem", chunks: 2, kind: "insight" },
] as const;

const JD_ROWS = [
  {
    requirement: "Multi-tenant pgvector + BM25 hybrid retrieval",
    status: "Strong" as const,
    detail: "0.65/0.35 RRF fusion scoped strictly by candidate_id.",
    citation: "C2",
  },
  {
    requirement: "Sub-50ms p95 latency at >10M chunks",
    status: "Strong" as const,
    detail: "Held 34ms p95 across 42M chunks via Redis cache.",
    citation: "C1",
  },
  {
    requirement: "Automated citation & prompt-injection guardrails",
    status: "Partial" as const,
    detail: "Citation verification confirmed; no SOC 2 artifact attached.",
    citation: "C3",
  },
  {
    requirement: "COBOL / legacy mainframe migration",
    status: "Missing" as const,
    detail: "Zero matching chunks found across PDFs and GitHub docs.",
    citation: null,
  },
];

export function InteractiveProofStage() {
  const [mode, setMode] = useState<StageMode>("chat");
  const [activeQueryId, setActiveQueryId] = useState<string>("latency");
  const [selectedCitationKey, setSelectedCitationKey] = useState<string>("C1");

  const activeQuery =
    STARTER_QUERIES.find((q) => q.id === activeQueryId) ?? STARTER_QUERIES[0];
  const inspectedCitation = CITATIONS[selectedCitationKey] ?? CITATIONS.C1;

  function handleSelectQuery(query: StarterQuery) {
    setActiveQueryId(query.id);
    if (query.citationKeys.length > 0) {
      setSelectedCitationKey(query.citationKeys[0]);
    }
  }

  return (
    <div
      data-frame=""
      className="stage-ui overflow-hidden rounded-2xl border border-[var(--rule)] bg-[var(--card)] text-left"
    >
      {/* Window Chrome */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--rule)] bg-[var(--surface-low)] px-4 py-2.5">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5" aria-hidden="true">
            <span className="h-2.5 w-2.5 rounded-full bg-[color-mix(in_srgb,var(--ink)_22%,transparent)]" />
            <span className="h-2.5 w-2.5 rounded-full bg-[color-mix(in_srgb,var(--ink)_16%,transparent)]" />
            <span className="h-2.5 w-2.5 rounded-full bg-[color-mix(in_srgb,var(--ink)_11%,transparent)]" />
          </div>
          <span className="hidden rounded-md border border-[var(--rule)] bg-[var(--paper)] px-2.5 py-0.5 font-mono text-[11px] text-[var(--soft)] sm:inline-flex">
            prooffolio.app/u/ada-systems
          </span>
        </div>

        {/* Segmented Mode Tabs */}
        <div
          role="tablist"
          aria-label="ProofFolio interactive preview modes"
          data-frame=""
          className="inline-flex items-center rounded-full border border-[var(--rule)] bg-[var(--paper)] p-0.5"
        >
          {(
            [
              { id: "chat", label: "Evidence Chat", icon: MessageSquareText },
              { id: "ledger", label: "Portfolio Ledger", icon: ScrollText },
              { id: "jd", label: "JD Fit Matrix", icon: Target },
            ] as const
          ).map((tab) => {
            const Icon = tab.icon;
            const active = mode === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setMode(tab.id)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                  active
                    ? "bg-[var(--ink)] text-[var(--paper)]"
                    : "text-[var(--soft)] hover:text-[var(--ink)]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" strokeWidth={1.8} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <span className="hidden items-center gap-1.5 rounded-full border border-[var(--rule)] bg-[var(--verified-bg)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--verified-ink)] lg:inline-flex">
          <Lock className="h-3 w-3" />
          Sandbox Preview
        </span>
      </div>

      {/* Main Stage Grid */}
      <div className="grid min-h-[320px] grid-cols-1 divide-y divide-[var(--rule)] md:grid-cols-[220px_1fr] md:divide-x md:divide-y-0 lg:grid-cols-[220px_1fr_285px]">
        {/* Left Evidence Sources Sidebar */}
        <aside
          data-frame=""
          className="hidden flex-col justify-between bg-[var(--surface-low)]/65 p-4 md:flex"
        >
          <div>
            <div className="font-mono text-[10px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Indexed Sources
            </div>
            <ul className="mt-3 space-y-1.5">
              {SOURCES.map((src) => {
                const Icon =
                  src.kind === "pdf"
                    ? FileText
                    : src.kind === "code"
                      ? FolderGit2
                      : src.kind === "doc"
                        ? FileCode2
                        : Sparkles;
                return (
                  <li
                    key={src.name}
                    className="flex items-start justify-between gap-2 rounded-lg border border-transparent px-2 py-1.5 text-xs text-[var(--ink)] hover:border-[var(--rule)] hover:bg-[var(--card)]"
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <Icon className="h-3.5 w-3.5 shrink-0 text-[var(--soft)]" />
                      <span className="truncate font-mono text-[11px]">{src.name}</span>
                    </span>
                    <span
                      data-count={String(src.chunks)}
                      className="shrink-0 font-mono text-[10px] tabular-nums text-[var(--quiet)]"
                    >
                      {src.chunks}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>

          <div
            data-frame=""
            className="mt-6 rounded-lg border border-[var(--rule)] bg-[var(--card)] p-3"
          >
            <div className="flex items-center gap-1.5 font-mono text-[10px] font-medium text-[var(--verified-ink)]">
              <ShieldCheck className="h-3.5 w-3.5" />
              SQL Tenant Guard
            </div>
            <p className="mt-1 font-mono text-[10px] leading-relaxed text-[var(--soft)]">
              WHERE candidate_id = $1
            </p>
          </div>
        </aside>

        {/* Center Interactive Pane */}
        <div data-frame="" role="tabpanel" className="flex flex-col p-4 sm:p-5">
          <div data-instant="" className="flex flex-1 flex-col">
          {mode === "chat" && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-[var(--quiet)]">
                  Recruiter Query • Hybrid RAG
                </span>
                <span
                  className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-mono text-[10px] font-medium ${
                    activeQuery.status === "verified"
                      ? "bg-[var(--verified-bg)] text-[var(--verified-ink)]"
                      : "bg-[var(--surface-mid)] text-[var(--soft)]"
                  }`}
                >
                  {activeQuery.status === "verified" ? (
                    <CheckCircle2 className="h-3 w-3" />
                  ) : (
                    <AlertCircle className="h-3 w-3" />
                  )}
                  {activeQuery.statusLabel}
                </span>
              </div>

              {/* Starter query buttons */}
              <div className="mt-3 flex flex-wrap gap-2">
                {STARTER_QUERIES.map((query) => {
                  const selected = query.id === activeQuery.id;
                  return (
                    <button
                      key={query.id}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => handleSelectQuery(query)}
                      className={`rounded-full border px-3 py-1.5 text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                        selected
                          ? "border-[var(--ink)] bg-[var(--ink)] font-medium text-[var(--paper)]"
                          : "border-[var(--rule)] bg-[var(--paper)] text-[var(--soft)] hover:border-[var(--ink)]/35 hover:text-[var(--ink)]"
                      }`}
                    >
                      {query.prompt}
                    </button>
                  );
                })}
              </div>

              {/* Active Q&A thread */}
              <div className="mt-3.5 flex-1 space-y-3">
                <div className="ml-auto max-w-[90%] rounded-xl rounded-br-sm bg-[var(--ink)] px-4 py-2.5 text-sm leading-relaxed text-[var(--paper)]">
                  {activeQuery.prompt}
                </div>

                <div className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4 text-sm leading-relaxed text-[var(--ink)]">
                  <p>
                    {activeQuery.answerParts.map((part, idx) =>
                      part.citation ? (
                        <button
                          key={`${activeQuery.id}-${idx}`}
                          type="button"
                          onClick={() => setSelectedCitationKey(part.citation ?? "C1")}
                          aria-label={`Inspect citation ${part.citation}`}
                          aria-pressed={selectedCitationKey === part.citation}
                          className={`mx-0.5 inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[11px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                            selectedCitationKey === part.citation
                              ? "border-[var(--accent-gold-ink)] bg-[var(--accent-gold)] text-[#1a1a18]"
                              : "border-[var(--rule)] bg-[var(--surface-low)] text-[var(--ink)] hover:border-[var(--accent-ochre)]"
                          }`}
                        >
                          [{part.citation}]
                        </button>
                      ) : (
                        <span key={`${activeQuery.id}-${idx}`}>{part.text}</span>
                      ),
                    )}
                  </p>

                  {activeQuery.citationKeys.length > 0 ? (
                    <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[var(--rule)] pt-3">
                      <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--quiet)]">
                        Click badge to inspect:
                      </span>
                      {activeQuery.citationKeys.map((key) => {
                        const cit = CITATIONS[key];
                        if (!cit) return null;
                        return (
                          <button
                            key={key}
                            type="button"
                            onClick={() => setSelectedCitationKey(key)}
                            className="inline-flex items-center gap-1 rounded-md border border-[var(--rule)] bg-[var(--card)] px-2 py-0.5 font-mono text-[11px] text-[var(--soft)] transition-colors hover:border-[var(--accent-ochre)] hover:text-[var(--ink)]"
                          >
                            <span className="font-semibold text-[var(--ink)]">[{key}]</span>
                            <span>{cit.label}</span>
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="mt-3 border-t border-[var(--rule)] pt-3 font-mono text-[11px] text-[var(--quiet)]">
                      Retrieval similarity fell below threshold (0.42 &lt; 0.62). Refusal enforced.
                    </div>
                  )}
                </div>
              </div>
            </>
          )}

          {mode === "ledger" && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--rule)] pb-3">
                <div>
                  <h3 className="editorial-serif text-xl text-[var(--ink)]">Ada Systems</h3>
                  <p className="text-xs text-[var(--soft)]">
                    Staff Distributed AI &amp; Backend Engineer • Bengaluru / Remote
                  </p>
                </div>
                <span className="rounded-full bg-[var(--verified-bg)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--verified-ink)]">
                  31 Verified Chunks
                </span>
              </div>

              <div className="space-y-3">
                <div className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-sm font-medium text-[var(--ink)]">
                      Meridian Cloud Systems
                    </span>
                    <span className="font-mono text-[11px] text-[var(--quiet)]">
                      2023 – Present
                    </span>
                  </div>
                  <div className="text-xs text-[var(--soft)]">Staff Systems Engineer</div>
                  <ul className="mt-2.5 space-y-1.5 text-xs leading-relaxed text-[var(--ink)]">
                    <li>
                      • Held <strong className="font-semibold">34ms p95</strong> retrieval across
                      42M chunks via Redis{" "}
                      <code className="rounded bg-[var(--surface-mid)] px-1 font-mono text-[10px]">
                        index_version
                      </code>
                      .
                    </li>
                    <li>
                      • Cut tail latency from 290ms across 120 tenant workspaces.
                    </li>
                  </ul>
                </div>

                <div className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-sm font-medium text-[var(--ink)]">vectorpulse</span>
                    <span className="font-mono text-[11px] text-[var(--quiet)]">
                      Open Source
                    </span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">
                    Tenant-isolated pgvector HNSW and BM25 RRF fusion retrieval engine.
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 pt-1">
                <div className="rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] p-3">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--quiet)]">
                    Retrieval &amp; Data
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {["PostgreSQL", "pgvector", "Redis", "BM25"].map((s) => (
                      <span
                        key={s}
                        className="rounded border border-[var(--rule)] bg-[var(--card)] px-2 py-0.5 font-mono text-[10px] text-[var(--ink)]"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] p-3">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--quiet)]">
                    Systems &amp; Web
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {["Python", "FastAPI", "Next.js", "TypeScript"].map((s) => (
                      <span
                        key={s}
                        className="rounded border border-[var(--rule)] bg-[var(--card)] px-2 py-0.5 font-mono text-[10px] text-[var(--ink)]"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {mode === "jd" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--rule)] pb-3">
                <div>
                  <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                    Target JD Brief
                  </div>
                  <h3 className="text-sm font-semibold text-[var(--ink)]">
                    Principal Retrieval Engineer • Northstar AI
                  </h3>
                </div>
                <span className="rounded-full bg-[var(--accent-gold)] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[#1a1a18]">
                  2 Strong • 1 Partial • 1 Gap
                </span>
              </div>

              <div className="space-y-2.5">
                {JD_ROWS.map((row) => (
                  <div
                    key={row.requirement}
                    className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3.5"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <span className="text-xs font-medium text-[var(--ink)]">
                        {row.requirement}
                      </span>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                          row.status === "Strong"
                            ? "bg-[var(--verified-bg)] text-[var(--verified-ink)]"
                            : row.status === "Partial"
                              ? "bg-[color-mix(in_srgb,var(--accent-gold)_38%,transparent)] text-[var(--accent-gold-ink)]"
                              : "bg-[var(--surface-mid)] text-[var(--soft)]"
                        }`}
                      >
                        {row.status}
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
                      {row.detail}
                    </p>
                    {row.citation ? (
                      <button
                        type="button"
                        onClick={() => setSelectedCitationKey(row.citation)}
                        className="mt-2 inline-flex items-center gap-1 rounded border border-[var(--rule)] bg-[var(--card)] px-2 py-0.5 font-mono text-[10px] font-semibold text-[var(--ink)] transition-colors hover:border-[var(--accent-ochre)]"
                      >
                        Inspect [{row.citation}]
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>
            </div>
          )}
          </div>
        </div>

        {/* Right Inline Source Inspector Pane */}
        <aside
          data-frame=""
          className="border-t border-[var(--rule)] bg-[var(--surface-low)]/50 p-4 sm:p-5 lg:border-t-0"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-[10px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Source Inspector
            </span>
            <span
              data-instant=""
              className="rounded bg-[var(--accent-gold)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#1a1a18]"
            >
              [{inspectedCitation.key}]
            </span>
          </div>

          <div
            data-frame=""
            className="mt-3 rounded-xl border border-[var(--rule)] border-l-4 border-l-[var(--accent-gold)] bg-[var(--card)] p-4"
          >
            <div data-instant="">
              <div className="font-mono text-[11px] font-medium text-[var(--ink)]">
                {inspectedCitation.sourceTitle}
              </div>
              <div className="mt-1 text-[11px] text-[var(--soft)]">
                {inspectedCitation.sectionLabel}
                {inspectedCitation.pageNumber ? ` • Page ${inspectedCitation.pageNumber}` : ""}
              </div>

              <blockquote className="mt-3 border-t border-[var(--rule)] pt-3 text-xs leading-relaxed text-[var(--ink)]">
                “{inspectedCitation.excerpt}”
              </blockquote>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--rule)] pt-2.5 font-mono text-[10px] text-[var(--quiet)]">
                <span>{inspectedCitation.chunkId}</span>
                <span className="text-[var(--verified-ink)]">cos {inspectedCitation.score}</span>
              </div>
            </div>
          </div>

          <div className="mt-3 flex items-center gap-1.5 text-[11px] text-[var(--soft)]">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[var(--verified-ink)]" />
            Verified against indexed chunk hash
          </div>
        </aside>
      </div>
    </div>
  );
}
