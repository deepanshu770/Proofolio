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
  sectionLabel: string;
  pageNumber: number | null;
  docId: string;
  metaTag: string;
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
    label: "GitHub: PrimeDeal",
    sourceTitle: "deepanshu770/PrimeDeal",
    sectionLabel: "Architecture Overview • Terraform & CI/CD",
    pageNumber: null,
    docId: "gh-primedeal",
    metaTag: "11 chunks",
    excerpt:
      "The infrastructure is provisioned completely via Terraform on AWS (us-east-2), following Well-Architected Framework pillars, with automated GitHub Actions CI/CD workflows.",
  },
  C2: {
    key: "C2",
    label: "GitHub: BrainXNew",
    sourceTitle: "deepanshu770/BrainXNew",
    sectionLabel: "Real-Time Audio & Tech Stack",
    pageNumber: null,
    docId: "gh-brainxnew",
    metaTag: "9 chunks",
    excerpt:
      "Built with React Native 0.79 and TypeScript, BrainX uses a custom Audio Engine on react-native-audio-api (Web Audio API) to synthesize sine waves in real time with react-native-mmkv storage.",
  },
  C3: {
    key: "C3",
    label: "Resume PDF",
    sourceTitle: "DeepanshuResume.pdf",
    sectionLabel: "Education & Experience",
    pageNumber: 1,
    docId: "doc-resume",
    metaTag: "6 chunks",
    excerpt:
      "Deepanshu Saini — MCA at Maulana Azad National Institute of Technology, Bhopal (2024–2027, 8.40 CGPA). Software Engineer at Agenty Analytics Pvt Ltd (Jan 2022–Nov 2022).",
  },
};

const STARTER_QUERIES: StarterQuery[] = [
  {
    id: "primedeal",
    prompt: "How is PrimeDeal deployed on AWS?",
    status: "verified",
    statusLabel: "GitHub • Cited",
    answerParts: [
      {
        text: "PrimeDeal provisions AWS (us-east-2) infrastructure via Terraform and runs automated build and deploy pipelines through GitHub Actions CI/CD. ",
      },
      { text: "", citation: "C1" },
    ],
    citationKeys: ["C1"],
  },
  {
    id: "brainx",
    prompt: "How does BrainX generate binaural audio?",
    status: "verified",
    statusLabel: "GitHub • Cited",
    answerParts: [
      {
        text: "Instead of static MP3s, BrainX uses React Native 0.79, TypeScript, and react-native-audio-api to synthesize sine waves in real time with react-native-mmkv persistence. ",
      },
      { text: "", citation: "C2" },
    ],
    citationKeys: ["C2"],
  },
  {
    id: "cobol",
    prompt: "Years of COBOL mainframe experience?",
    status: "refusal",
    statusLabel: "0.38 Gate • Refused",
    answerParts: [
      {
        text: "No verified evidence for this appears in the candidate's indexed resume, GitHub docs, or papers.",
      },
    ],
    citationKeys: [],
  },
];

const SOURCES: readonly {
  name: string;
  chunks: number;
  kind: "pdf" | "code" | "doc" | "insight";
}[] = [
  { name: "deepanshu770/PrimeDeal", chunks: 11, kind: "code" },
  { name: "deepanshu770/BrainXNew", chunks: 9, kind: "code" },
  { name: "DeepanshuResume.pdf", chunks: 6, kind: "pdf" },
];

const JD_ROWS = [
  {
    requirement: "AWS & Terraform cloud infrastructure + CI/CD",
    status: "Strong" as const,
    detail: "Provisioned AWS (us-east-2) via Terraform with GitHub Actions CI/CD.",
    citation: "C1",
  },
  {
    requirement: "React Native & TypeScript mobile engineering",
    status: "Strong" as const,
    detail: "Engineered BrainX in React Native 0.79, TypeScript, and MMKV.",
    citation: "C2",
  },
  {
    requirement: "Industry software engineering & full-stack delivery",
    status: "Partial" as const,
    detail: "Agenty Analytics experience (2022); uncited claims auto-demote to gaps.",
    citation: "C3",
  },
  {
    requirement: "Production COBOL mainframe migration",
    status: "Missing" as const,
    detail: "Not found in candidate's portfolio.",
    citation: null,
  },
];

export function InteractiveProofStage() {
  const [mode, setMode] = useState<StageMode>("chat");
  const [activeQueryId, setActiveQueryId] = useState<string>("primedeal");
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
            /u/deepanshu770 • Deepanshu Saini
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
              { id: "ledger", label: "Portfolio Corpus", icon: ScrollText },
              { id: "jd", label: "JD Fit Preview", icon: Target },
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
          Verified Corpus Preview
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
              3 Docs • 26 Chunks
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
              WHERE c.candidate_id = :id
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
                    Hybrid RAG • top-5 chunks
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
                          Inspect chunk:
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
                        Gated by MIN_COSINE_RELEVANCE (0.38) with 0 lexical hits. Refusal enforced.
                      </div>
                    )}
                  </div>
                </div>
              </>
            )}

            {mode === "ledger" && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--rule)] pb-3">
                  <div>
                    <h3 className="editorial-serif text-xl text-[var(--ink)]">
                      Deepanshu Saini (@deepanshu770)
                    </h3>
                    <p className="text-xs text-[var(--soft)]">
                      Software Engineer &amp; MCA Student • MANIT Bhopal
                    </p>
                  </div>
                  <span className="rounded-full bg-[var(--verified-bg)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--verified-ink)]">
                    26 Indexed Chunks
                  </span>
                </div>

                <div className="space-y-2.5">
                  <div className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3.5">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="text-sm font-medium text-[var(--ink)]">
                        Resume (DeepanshuResume.pdf)
                      </span>
                      <span className="font-mono text-[11px] text-[var(--quiet)]">
                        6 chunks
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">
                      Summary &amp; Skills, Agenty Analytics Pvt Ltd role, PrimeDeal &amp; BrainX projects, and MANIT/MDU education (0 sanitizer flags).
                    </p>
                  </div>

                  <div className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3.5">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="text-sm font-medium text-[var(--ink)]">
                        Synced GitHub Markdown Docs
                      </span>
                      <span className="font-mono text-[11px] text-[var(--quiet)]">
                        20 chunks
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">
                      deepanshu770/PrimeDeal (11 chunks) and deepanshu770/BrainXNew (9 chunks), fence-safe heading chunks with websearch_to_tsquery FTS.
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 pt-1">
                  <div className="rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] p-3">
                    <div className="font-mono text-[10px] uppercase tracking-wider text-[var(--quiet)]">
                      Active Stack
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {["PostgreSQL 16", "pgvector 768d", "Redis 7", "FastAPI"].map((s) => (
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
                      Gemini Defaults
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {["3.5-flash-lite", "3.1-flash-lite", "embedding-2"].map((s) => (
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
              <div className="space-y-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--rule)] pb-3">
                  <div>
                    <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                      3-Step Pipeline • Illustrative Output
                    </div>
                    <h3 className="text-sm font-semibold text-[var(--ink)]">
                      Extract (≤9 reqs) → Retrieve (k=3) → Cite or Demote
                    </h3>
                  </div>
                  <span className="rounded-full bg-[var(--accent-gold)] px-2.5 py-0.5 font-mono text-[10px] font-semibold text-[#1a1a18]">
                    2 Strong • 1 Partial • 1 Gap
                  </span>
                </div>

                <div className="space-y-2">
                  {JD_ROWS.map((row) => (
                    <div
                      key={row.requirement}
                      className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3"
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
                      <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">
                        {row.detail}
                      </p>
                      {row.citation ? (
                        <button
                          type="button"
                          onClick={() => setSelectedCitationKey(row.citation)}
                          className="mt-1.5 inline-flex items-center gap-1 rounded border border-[var(--rule)] bg-[var(--card)] px-2 py-0.5 font-mono text-[10px] font-semibold text-[var(--ink)] transition-colors hover:border-[var(--accent-ochre)]"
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
                <span>{inspectedCitation.docId}</span>
                <span className="text-[var(--verified-ink)]">{inspectedCitation.metaTag}</span>
              </div>
            </div>
          </div>

          <div className="mt-3 flex items-center gap-1.5 text-[11px] text-[var(--soft)]">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[var(--verified-ink)]" />
            Indexed chunks from Deepanshu Saini (/u/deepanshu770)
          </div>
        </aside>
      </div>
    </div>
  );
}
