"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import type { CitationInfo } from "@/lib/types";

const CitationDrawer = dynamic(
  () => import("@/components/CitationDrawer").then((m) => m.CitationDrawer),
  { ssr: false },
);

interface DemoCitationPreviewProps {
  sampleCitation: CitationInfo;
}

export function DemoCitationPreview({ sampleCitation }: DemoCitationPreviewProps) {
  const [citation, setCitation] = useState<{ label: string; data: CitationInfo } | null>(null);

  return (
    <>
      <aside className="h-fit rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6 lg:sticky lg:top-20">
        <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
          Citation Preview
        </div>
        <h2 className="mt-1 font-serif text-2xl font-normal tracking-[-0.015em] text-[var(--ink)]">
          Interactive Citation Preview
        </h2>
        <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
          On live published portfolios (/u/[slug]), recruiters stream answers directly against
          your indexed PDFs and GitHub docs.
        </p>
        <div className="mt-5 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4 text-sm leading-relaxed text-[var(--ink)]">
          Hybrid retrieval combines pgvector HNSW and PostgreSQL tsvector via weighted RRF
          (0.65 / 0.35, k=60) with a 0.38 cosine refusal gate{" "}
          <button
            type="button"
            onClick={() => setCitation({ label: "C1", data: sampleCitation })}
            className="mx-0.5 inline-flex items-center rounded-md border border-[var(--accent-ochre)]/40 bg-[var(--accent-gold)]/25 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--ink)] transition hover:bg-[var(--accent-gold)]/45 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
          >
            [C1]
          </button>
          .
        </div>
        <p className="mt-4 font-mono text-[11px] text-[var(--quiet)]">
          Click{" "}
          <span className="font-semibold text-[var(--accent-gold-ink)]">[C1]</span> above to
          inspect the Citation Drawer.
        </p>
      </aside>

      {citation ? (
        <CitationDrawer citation={citation} onClose={() => setCitation(null)} />
      ) : null}
    </>
  );
}
