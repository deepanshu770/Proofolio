"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, Check, CheckCircle2, Copy, Download, Loader2, Sparkles } from "lucide-react";

import { fetchJson, getErrorMessage, isAbortError } from "@/lib/api-error";
import { getPublicApiBaseUrl } from "@/lib/sse";
import type { CitationInfo, CitationRef, JDFitResponse } from "@/lib/types";

interface JdFitPanelProps {
  slug: string;
  onInspectCitation: (label: string, citation: CitationInfo) => void;
}

const STEPS = [
  "1. Extract Requirements",
  "2. Retrieve Evidence",
  "3. Verify Grounding",
];

export function JdFitPanel({ slug, onInspectCitation }: JdFitPanelProps) {
  const storageKey = `prooffolio:jdfit:${slug}`;
  const [jobDescription, setJobDescription] = useState("");
  const [lastAnalyzedJd, setLastAnalyzedJd] = useState<string | null>(null);
  const [hydrated, setHydrated] = useState(false);
  const [loading, setLoading] = useState(false);
  const [stepIdx, setStepIdx] = useState(0);
  const [result, setResult] = useState<JDFitResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const analyzeAbortRef = useRef<AbortController | null>(null);
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      analyzeAbortRef.current?.abort();
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      try {
        const raw = window.sessionStorage.getItem(storageKey);
        if (raw) {
          const parsed = JSON.parse(raw) as {
            jobDescription?: string;
            lastAnalyzedJd?: string | null;
            result?: JDFitResponse | null;
          };
          if (typeof parsed.jobDescription === "string") setJobDescription(parsed.jobDescription);
          if (parsed.lastAnalyzedJd !== undefined) setLastAnalyzedJd(parsed.lastAnalyzedJd);
          if (parsed.result) setResult(parsed.result);
        }
      } catch {
        // ignore invalid sessionStorage state
      } finally {
        setHydrated(true);
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [storageKey]);

  useEffect(() => {
    if (!hydrated) return;
    try {
      window.sessionStorage.setItem(
        storageKey,
        JSON.stringify({ jobDescription, lastAnalyzedJd, result }),
      );
    } catch {
      // ignore storage quota errors
    }
  }, [hydrated, storageKey, jobDescription, lastAnalyzedJd, result]);

  const normalizedJd = jobDescription.trim();
  const isUnchanged = result !== null && lastAnalyzedJd === normalizedJd;

  const handleAnalyze = async () => {
    if (normalizedJd.length < 20 || loading || isUnchanged) return;
    analyzeAbortRef.current?.abort();
    const controller = new AbortController();
    analyzeAbortRef.current = controller;

    setLoading(true);
    setErrorMsg(null);
    setStepIdx(0);

    const t1 = setTimeout(() => setStepIdx(1), 900);
    const t2 = setTimeout(() => setStepIdx(2), 2400);

    try {
      const data = await fetchJson<JDFitResponse>(
        `${getPublicApiBaseUrl()}/api/public/u/${encodeURIComponent(slug)}/jd-fit`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ job_description: jobDescription }),
          signal: controller.signal,
          timeoutMs: 60_000,
          fallbackError: "JD Fit analysis failed.",
        },
      );
      setResult(data);
      setLastAnalyzedJd(normalizedJd);
    } catch (err) {
      if (!isAbortError(err)) {
        setErrorMsg(getErrorMessage(err, "Failed to analyze job description."));
      }
    } finally {
      clearTimeout(t1);
      clearTimeout(t2);
      if (analyzeAbortRef.current === controller) {
        analyzeAbortRef.current = null;
        setLoading(false);
      }
    }
  };

  const openCitationRef = (ref: CitationRef, index: number) => {
    onInspectCitation(`J${index + 1}`, {
      chunk_id: ref.chunk_id,
      document_id: "",
      source_type: "evidence",
      section_label: ref.section_label,
      page_number: ref.page_number,
      excerpt: ref.excerpt,
      source_url: ref.source_url,
    });
  };

  const handleCopyMarkdown = async () => {
    if (!result?.markdown_export) return;
    try {
      await navigator.clipboard.writeText(result.markdown_export);
      setCopied(true);
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      copyTimerRef.current = setTimeout(() => setCopied(false), 2000);
    } catch {
      setErrorMsg("Unable to copy to clipboard. Use Download .md instead.");
    }
  };

  const handleDownloadMarkdown = () => {
    if (!result?.markdown_export) return;
    const blob = new Blob([result.markdown_export], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${slug}-jd-fit.md`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      {/* JD Input Ledger Card */}
      <div className="rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
              Automated Requirement Audit
            </div>
            <h2 className="mt-1 font-serif text-2xl font-normal tracking-[-0.02em] text-[var(--ink)]">
              Job Description Fit &amp; Gap Matrix
            </h2>
          </div>
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[var(--rule)] bg-[var(--surface-low)] text-[var(--accent-gold-ink)]">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
          </span>
        </div>

        <label
          htmlFor={`jd-input-${slug}`}
          className="mt-5 block font-mono text-xs font-medium text-[var(--soft)]"
        >
          Paste Job Description (min 20 characters)
        </label>
        <textarea
          id={`jd-input-${slug}`}
          rows={6}
          value={jobDescription}
          onChange={(e) => setJobDescription(e.target.value)}
          placeholder="Paste full job description here..."
          className="mt-2 w-full rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3.5 text-sm leading-relaxed text-[var(--ink)] placeholder:text-[var(--quiet)] focus:border-[var(--accent-ochre)] focus:bg-[var(--card)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-ochre)]/35"
        />

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <span className="font-mono text-xs tabular-nums text-[var(--quiet)]">
            {jobDescription.length} / 15,000 chars
            {isUnchanged ? " · Edit JD to re-analyze" : ""}
          </span>
          <button
            type="button"
            onClick={() => void handleAnalyze()}
            disabled={loading || normalizedJd.length < 20 || isUnchanged}
            className="btn-pill-gold px-5 py-2.5 text-xs disabled:cursor-not-allowed disabled:opacity-45"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
            {loading ? "Analyzing..." : isUnchanged ? "Analyzed" : "Analyze Candidate Fit"}
          </button>
        </div>

        {loading && (
          <div className="mt-4 grid gap-2.5 rounded-xl border border-[var(--rule)] bg-[var(--surface-low)] p-3.5 sm:grid-cols-3">
            {STEPS.map((label, idx) => (
              <div
                key={label}
                className={`flex items-center gap-2 font-mono text-xs ${
                  idx <= stepIdx ? "font-medium text-[var(--ink)]" : "text-[var(--quiet)]"
                }`}
              >
                {idx < stepIdx ? (
                  <CheckCircle2
                    className="h-3.5 w-3.5 shrink-0 text-[var(--verified-ink)]"
                    aria-hidden="true"
                  />
                ) : idx === stepIdx ? (
                  <Loader2
                    className="h-3.5 w-3.5 shrink-0 animate-spin text-[var(--accent-gold-ink)]"
                    aria-hidden="true"
                  />
                ) : (
                  <span
                    className="h-3.5 w-3.5 shrink-0 rounded-full border border-[var(--rule)]"
                    aria-hidden="true"
                  />
                )}
                <span>{label}</span>
              </div>
            ))}
          </div>
        )}

        {errorMsg && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-[var(--error-ink)]/25 bg-[var(--error-bg)] p-3.5 text-xs text-[var(--error-ink)]"
          >
            {errorMsg}
          </div>
        )}
      </div>

      {/* Assessment Report */}
      {result && (
        <div className="space-y-7 rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-6">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--rule)] pb-5">
            <div className="min-w-0 flex-1">
              <span className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--quiet)]">
                Role Assessment Brief
              </span>
              <h3 className="mt-1 font-serif text-2xl font-normal tracking-[-0.02em] text-[var(--ink)]">
                {result.role_title}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-[var(--soft)]">
                {result.overall_summary}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopyMarkdown()}
                className="btn-pill-line px-3.5 py-2 text-xs"
              >
                {copied ? (
                  <Check className="h-3.5 w-3.5 text-[var(--verified-ink)]" aria-hidden="true" />
                ) : (
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {copied ? "Copied" : "Copy Markdown Brief"}
              </button>
              <button
                type="button"
                onClick={handleDownloadMarkdown}
                className="btn-pill-line px-3.5 py-2 text-xs"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Download .md
              </button>
            </div>
          </div>

          {result.strong_evidence.length > 0 && (
            <section className="space-y-3">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-[0.08em] text-[var(--verified-ink)]">
                Strong Evidence ({result.strong_evidence.length})
              </h4>
              <div className="space-y-2.5">
                {result.strong_evidence.map((item, idx) => (
                  <div
                    key={`${item.requirement}-${idx}`}
                    className="rounded-xl border border-[var(--rule)] border-l-4 border-l-[var(--verified-ink)] bg-[var(--verified-bg)] p-4"
                  >
                    <div className="text-sm font-semibold text-[var(--ink)]">
                      {item.requirement}
                    </div>
                    <p className="mt-1 text-sm leading-relaxed text-[var(--ink)]/90">
                      {item.explanation}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {item.citations.map((cite, cIdx) => (
                        <button
                          key={`${cite.chunk_id}-${cIdx}`}
                          type="button"
                          onClick={() => openCitationRef(cite, cIdx)}
                          className="rounded-full border border-[var(--rule)] bg-[var(--card)] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ink)] transition hover:border-[var(--accent-ochre)]/50 hover:bg-[var(--accent-gold)]/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
                        >
                          {cite.section_label}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {result.partial_evidence.length > 0 && (
            <section className="space-y-3">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-[0.08em] text-[var(--warn-ink)]">
                Partial Evidence ({result.partial_evidence.length})
              </h4>
              <div className="space-y-2.5">
                {result.partial_evidence.map((item, idx) => (
                  <div
                    key={`${item.requirement}-${idx}`}
                    className="rounded-xl border border-[var(--warn-ink)]/30 border-l-4 border-l-[var(--warn-ink)] bg-[var(--surface-low)] p-4"
                  >
                    <div className="text-sm font-semibold text-[var(--ink)]">
                      {item.requirement}
                    </div>
                    <p className="mt-1 text-sm leading-relaxed text-[var(--ink)]/90">
                      {item.explanation}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {item.citations.map((cite, cIdx) => (
                        <button
                          key={`${cite.chunk_id}-${cIdx}`}
                          type="button"
                          onClick={() => openCitationRef(cite, cIdx)}
                          className="rounded-full border border-[var(--warn-ink)]/35 bg-[var(--card)] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ink)] transition hover:border-[var(--accent-ochre)]/60 hover:bg-[var(--accent-gold)]/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
                        >
                          {cite.section_label}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {result.missing_gaps.length > 0 && (
            <section className="space-y-3">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-[0.08em] text-[var(--error-ink)]">
                Missing / Unverified Gaps ({result.missing_gaps.length})
              </h4>
              <div className="space-y-2">
                {result.missing_gaps.map((gap, idx) => (
                  <div
                    key={`${gap.requirement}-${idx}`}
                    className="flex items-start gap-2.5 rounded-xl border border-[var(--error-ink)]/25 border-l-4 border-l-[var(--error-ink)] bg-[var(--error-bg)] p-4 text-sm leading-relaxed"
                  >
                    <AlertCircle
                      className="mt-0.5 h-4 w-4 shrink-0 text-[var(--error-ink)]"
                      aria-hidden="true"
                    />
                    <div>
                      <span className="font-semibold text-[var(--ink)]">{gap.requirement}:</span>{" "}
                      <span className="text-[var(--ink)]/85">{gap.reason_missing}</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {result.interview_questions.length > 0 && (
            <section className="space-y-3">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-[0.08em] text-[var(--quiet)]">
                Tailored Interview Questions
              </h4>
              <div className="space-y-3">
                {result.interview_questions.map((q, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4"
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px] uppercase tracking-[0.06em] text-[var(--quiet)]">
                      <span>Anchor: {q.anchored_project_or_paper}</span>
                      <span className="rounded-full border border-[var(--rule)] bg-[var(--surface-mid)] px-2 py-0.5 text-[var(--ink)]">
                        {String(idx + 1).padStart(2, "0")}
                      </span>
                    </div>
                    <p className="mt-2 font-serif text-lg font-normal leading-snug tracking-[-0.01em] text-[var(--ink)]">
                      {q.question}
                    </p>
                    <p className="mt-2.5 rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] px-3.5 py-2.5 text-xs leading-relaxed text-[var(--soft)]">
                      <span className="font-semibold text-[var(--ink)]">What to listen for:</span>{" "}
                      {q.what_to_listen_for}
                    </p>
                    {q.citations.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {q.citations.map((cite, cIdx) => (
                          <button
                            key={`${cite.chunk_id}-${cIdx}`}
                            type="button"
                            onClick={() => openCitationRef(cite, cIdx)}
                            className="rounded-full border border-[var(--rule)] bg-[var(--card)] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ink)] transition hover:border-[var(--accent-ochre)]/50 hover:bg-[var(--accent-gold)]/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
                          >
                            {cite.section_label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
