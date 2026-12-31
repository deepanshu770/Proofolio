"use client";

import { useEffect } from "react";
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
  portfolio_inventory: "Portfolio Inventory",
};

export function CitationDrawer({ citation, onClose }: CitationDrawerProps) {
  useEffect(() => {
    if (!citation) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [citation, onClose]);

  if (!citation) return null;

  const { label, data } = citation;
  const safeUrl = sanitizeExternalHref(data.source_url);
  const sourceTypeLabel = SOURCE_LABELS[data.source_type] ?? data.source_type;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/35 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="Citation Inspector"
      onClick={onClose}
    >
      <aside
        className="flex h-full w-full max-w-md flex-col border-l border-[var(--rule)] bg-[var(--card)] text-[var(--ink)] shadow-[0_16px_48px_-12px_rgba(0,0,0,0.35)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[var(--rule)] bg-[var(--surface-low)] px-6 py-4">
          <div className="flex items-center gap-2.5">
            <span className="rounded-full border border-[var(--accent-ochre)]/50 bg-[var(--accent-gold)]/25 px-2.5 py-0.5 font-mono text-xs font-semibold text-[var(--ink)]">
              [{label}]
            </span>
            <h2 className="font-serif text-lg font-normal tracking-[-0.015em] text-[var(--ink)]">
              Source Evidence Inspector
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-transparent text-[var(--soft)] transition hover:border-[var(--rule)] hover:bg-[var(--surface-mid)] hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
            aria-label="Close drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-6">
          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Source Type
            </div>
            <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-[var(--rule)] bg-[var(--verified-bg)] px-3 py-1 font-mono text-xs font-medium text-[var(--verified-ink)]">
              <FileText className="h-3.5 w-3.5" />
              {sourceTypeLabel}
              {data.page_number ? ` · Page ${data.page_number}` : ""}
            </div>
          </div>

          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Section / Location
            </div>
            <p className="mt-1.5 font-serif text-lg font-normal leading-snug tracking-[-0.01em] text-[var(--ink)]">
              {data.section_label}
            </p>
          </div>

          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Verified Excerpt
            </div>
            <blockquote className="mt-2 rounded-xl border border-[var(--rule)] border-l-4 border-l-[var(--accent-ochre)] bg-[var(--surface-low)] p-4 text-sm leading-relaxed text-[var(--ink)]">
              {data.excerpt}
            </blockquote>
          </div>

          {safeUrl && (
            <div>
              <a
                href={safeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-pill-line px-4 py-2 text-xs"
              >
                Open Original Source
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          )}

          <div className="border-t border-[var(--rule)] pt-5">
            <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Chunk Identifier
            </div>
            <code className="mt-2 block break-all rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] px-3 py-2 font-mono text-xs text-[var(--soft)]">
              {data.chunk_id}
            </code>
          </div>
        </div>

        <div className="border-t border-[var(--rule)] bg-[var(--surface-low)] px-6 py-3 font-mono text-[11px] text-[var(--quiet)]">
          Press Esc or click outside to close
        </div>
      </aside>
    </div>
  );
}
