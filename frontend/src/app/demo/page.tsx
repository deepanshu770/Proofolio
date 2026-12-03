"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowRight, ShieldCheck } from "lucide-react";

import { CitationDrawer } from "@/components/CitationDrawer";
import { PortfolioContent } from "@/components/PortfolioContent";
import type { CitationInfo, PublicPortfolioResponse } from "@/lib/types";

const SAMPLE_PORTFOLIO: PublicPortfolioResponse = {
  slug: "sample-engineer",
  github_username: "ada-systems",
  starter_prompts: [
    "How did you cut RAG tail latency?",
    "Walk through your pgvector + BM25 hybrid retrieval design.",
  ],
  documents: [
    {
      id: "demo-paper-1",
      source_type: "architecture_doc",
      title: "Hybrid RAG Architecture Whitepaper",
      linked_project_name: "ProofFolio Engine",
      source_url: "https://github.com",
    },
  ],
  profile_json: {
    full_name: "Ada Lovelace (Sample Portfolio)",
    headline: "Staff Distributed AI & Backend Engineer",
    location: "Bengaluru, India",
    summary:
      "8+ years building multi-tenant retrieval engines, streaming API gateways, and deterministic evaluation harnesses.",
    links: {
      github_url: "https://github.com",
      linkedin_url: "https://linkedin.com",
    },
    skill_groups: [
      { domain: "Backend & Data", skills: ["Python", "FastAPI", "PostgreSQL", "pgvector", "Redis"] },
      { domain: "Frontend & Infra", skills: ["Next.js", "TypeScript", "Docker", "AWS S3"] },
    ],
    experience: [
      {
        company: "Agenty Analytics",
        role: "Staff Systems Engineer",
        period: "2023 – Present",
        location: "Remote",
        highlights: [
          "Designed tenant-isolated pgvector HNSW + tsvector hybrid retrieval with 38ms p95 query latency.",
          "Built automated prompt-injection sanitization and citation-verification guardrails.",
        ],
        technologies: ["Python", "FastAPI", "PostgreSQL", "Redis"],
      },
    ],
    projects: [
      {
        name: "ProofFolio Engine",
        tagline: "Citation-grounded Hybrid RAG evidence engine for engineering hiring",
        repo_url: "https://github.com",
        highlights: [
          "Fuses dense embeddings with PostgreSQL BM25 ranking via weighted Reciprocal Rank Fusion.",
        ],
        technologies: ["pgvector", "Next.js", "Auth.js"],
      },
    ],
    education: [
      {
        institution: "IIT Madras",
        degree: "B.Tech in Computer Science",
        period: "2015 – 2019",
        details: [],
      },
    ],
    publications_or_achievements: [],
  },
};

const SAMPLE_CITATIONS: Record<string, CitationInfo> = {
  C1: {
    chunk_id: "sample-chunk-8f2a-4c11",
    document_id: "demo-paper-1",
    source_type: "architecture_doc",
    section_label: "Hybrid RAG Architecture Whitepaper, p.2",
    page_number: 2,
    excerpt:
      "Weighted RRF (0.65 cosine + 0.35 BM25 ts_rank_cd) reduced retrieval misses on exact identifiers while preserving semantic recall at 38ms p95.",
    source_url: "https://github.com",
  },
};

export default function DemoPortfolioPage() {
  const [citation, setCitation] = useState<{ label: string; data: CitationInfo } | null>(null);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
          <div className="flex items-center gap-3">
            <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-semibold">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              ProofFolio
            </Link>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
              Sample Showcase
            </span>
          </div>
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white transition hover:bg-slate-800"
          >
            Build Your Own
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl gap-8 px-6 py-8 lg:grid-cols-[minmax(0,1fr)_380px]">
        <PortfolioContent portfolio={SAMPLE_PORTFOLIO} />

        <aside className="h-fit rounded-xl border border-slate-200 bg-white p-5 lg:sticky lg:top-6">
          <h2 className="text-sm font-semibold text-slate-900">Interactive Citation Preview</h2>
          <p className="mt-1 text-xs text-slate-500">
            On live published portfolios (/u/[slug]), recruiters stream answers directly against
            your indexed PDFs and GitHub docs.
          </p>
          <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-sm text-slate-800">
            The candidate lowered hybrid retrieval tail latency to 38ms p95 using weighted RRF over
            pgvector HNSW and PostgreSQL tsvector{" "}
            <button
              type="button"
              onClick={() => setCitation({ label: "C1", data: SAMPLE_CITATIONS.C1 })}
              className="inline-flex items-center rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200 hover:bg-emerald-100"
            >
              [C1]
            </button>
            .
          </div>
          <p className="mt-3 text-xs text-slate-500">
            Click <span className="font-mono text-emerald-700">[C1]</span> above to inspect the
            Citation Drawer.
          </p>
        </aside>
      </main>

      <CitationDrawer citation={citation} onClose={() => setCitation(null)} />
    </div>
  );
}
