"use client";

import { ExternalLink, FileText, X } from "lucide-react";

import { sanitizeExternalHref } from "@/lib/sse";
import type { CitationInfo } from "@/lib/types";

interface CitationDrawerProps {
  citation: { label: string; data: CitationInfo } | null;
  onClose: () => void;
}

const SOURCE_LABELS: Record<string, string> = {
  resume: "Resume",
  career_insight: "Career Insight",
  github_markdown: "GitHub Markdown",
  research_paper: "Research Paper",
  project_report: "Project Report",
  architecture_doc: "Architecture Doc",
};

export function CitationDrawer({ citation, onClose }: CitationDrawerProps) {
  if (!citation) return null;

  const { label, data } = citation;
  const safeUrl = sanitizeExternalHref(data.source_url);
  const sourceTypeLabel = SOURCE_LABELS[data.source_type] ?? data.source_type;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-ledger-ink/30 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Citation Inspector"
      onClick={onClose}
    >
      <aside
        className="flex h-full w-full max-w-md flex-col border-l border-ledger-ink/15 bg-ledger-surface shadow-[0_8px_24px_-4px_rgba(36,36,35,0.16)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-ledger-ink/10 bg-ledger-low px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="rounded border border-ledger-gold-ink/30 bg-ledger-gold px-2 py-0.5 font-mono text-xs font-semibold text-ledger-ink">
              [{label}]
            </span>
            <h2 className="text-sm font-semibold text-ledger-ink">Source Evidence Inspector</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-ledger-muted transition hover:bg-ledger-mid hover:text-ledger-ink"
            aria-label="Close drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Source Type
            </div>
            <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-md border border-ledger-ink/15 bg-ledger-verified px-2.5 py-1 font-mono text-xs font-medium text-ledger-verified-ink">
              <FileText className="h-3.5 w-3.5" />
              {sourceTypeLabel}
              {data.page_number ? ` • Page ${data.page_number}` : ""}
            </div>
          </div>

          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Section / Location
            </div>
            <p className="mt-1 text-sm font-semibold text-ledger-ink">{data.section_label}</p>
          </div>

          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Verified Excerpt
            </div>
            <blockquote className="mt-2 rounded-lg border border-ledger-ink/12 border-l-4 border-l-ledger-gold bg-ledger-low p-4 text-sm leading-relaxed text-ledger-ink">
              {data.excerpt}
            </blockquote>
          </div>

          {safeUrl && (
            <div>
              <a
                href={safeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-surface px-3.5 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-low"
              >
                Open Original Source
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          )}

          <div className="border-t border-ledger-ink/10 pt-4">
            <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Chunk Identifier
            </div>
            <code className="mt-1 block break-all rounded bg-ledger-low px-2.5 py-1.5 font-mono text-xs text-ledger-muted">
              {data.chunk_id}
            </code>
          </div>
        </div>
      </aside>
    </div>
  );
}
