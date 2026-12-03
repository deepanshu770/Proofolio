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
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/30"
      role="dialog"
      aria-modal="true"
      aria-label="Citation Inspector"
      onClick={onClose}
    >
      <aside
        className="flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <span className="rounded bg-emerald-50 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
              [{label}]
            </span>
            <h2 className="text-sm font-semibold text-slate-900">Source Evidence Inspector</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
            aria-label="Close drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          <div>
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Source Type
            </div>
            <div className="mt-1 inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-800">
              <FileText className="h-3.5 w-3.5 text-slate-500" />
              {sourceTypeLabel}
              {data.page_number ? ` • Page ${data.page_number}` : ""}
            </div>
          </div>

          <div>
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Section / Location
            </div>
            <p className="mt-1 text-sm font-medium text-slate-900">{data.section_label}</p>
          </div>

          <div>
            <div className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Verified Excerpt
            </div>
            <blockquote className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50/40 p-3.5 text-sm leading-relaxed text-slate-800">
              {data.excerpt}
            </blockquote>
          </div>

          {safeUrl && (
            <div>
              <a
                href={safeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 transition hover:bg-slate-50"
              >
                Open Original Source
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          )}

          <div className="border-t border-slate-100 pt-4">
            <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Chunk Identifier
            </div>
            <code className="mt-1 block break-all font-mono text-xs text-slate-600">
              {data.chunk_id}
            </code>
          </div>
        </div>
      </aside>
    </div>
  );
}
