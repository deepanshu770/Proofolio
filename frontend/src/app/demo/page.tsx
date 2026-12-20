import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { DemoCitationPreview } from "@/components/demo/DemoCitationPreview";
import { EditorialFooter } from "@/components/EditorialFooter";
import { EditorialHeader } from "@/components/EditorialHeader";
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

const SAMPLE_CITATION: CitationInfo = {
  chunk_id: "sample-chunk-8f2a-4c11",
  document_id: "demo-paper-1",
  source_type: "architecture_doc",
  section_label: "Hybrid RAG Architecture Whitepaper, p.2",
  page_number: 2,
  excerpt:
    "Weighted RRF (0.65 cosine + 0.35 BM25 ts_rank_cd) reduced retrieval misses on exact identifiers while preserving semantic recall at 38ms p95.",
  source_url: "https://github.com",
};

export default function DemoPortfolioPage() {
  return (
    <div className="flex min-h-screen flex-col bg-[var(--paper)] text-[var(--ink)]">
      <EditorialHeader
        maxWidth="workspace"
        themeControl="surfaces"
        breadcrumb={
          <span className="inline-flex items-center rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--soft)]">
            Sample Showcase
          </span>
        }
        rightSlot={
          <Link href="/dashboard" className="btn-pill-ink px-3.5 py-2 text-xs">
            Build Your Own
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        }
      />

      <div className="hatch relative flex-1">
        <main className="relative z-10 mx-auto grid max-w-7xl gap-8 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start lg:py-10">
          <PortfolioContent portfolio={SAMPLE_PORTFOLIO} />
          <DemoCitationPreview sampleCitation={SAMPLE_CITATION} />
        </main>
      </div>

      <EditorialFooter />
    </div>
  );
}
