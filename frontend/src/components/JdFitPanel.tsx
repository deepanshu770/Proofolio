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
      <div className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
        <div className="flex items-center justify-between">
          <div>
            <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Automated Requirement Audit
            </div>
            <h2 className="mt-1 text-base font-semibold text-ledger-ink">
              Job Description Fit & Gap Matrix
            </h2>
          </div>
          <Sparkles className="h-4 w-4 text-ledger-gold-ink" />
        </div>

        <label className="mt-4 block font-mono text-xs font-medium text-ledger-muted">
          Paste Job Description (min 20 characters)
        </label>
        <textarea
          rows={6}
          value={jobDescription}
          onChange={(e) => setJobDescription(e.target.value)}
          placeholder="Paste full job description here..."
          className="mt-1.5 w-full rounded-lg border border-ledger-ink/20 bg-ledger-canvas p-3 text-sm text-ledger-ink placeholder:text-ledger-muted/60 focus:bg-ledger-surface focus:outline-none focus:ring-2 focus:ring-ledger-gold"
        />

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <span className="font-mono text-xs tabular-nums text-ledger-muted">
            {jobDescription.length} / 15,000 chars
            {isUnchanged ? " • Edit JD to re-analyze" : ""}
          </span>
          <button
            type="button"
            onClick={() => void handleAnalyze()}
            disabled={loading || normalizedJd.length < 20 || isUnchanged}
            className="inline-flex items-center gap-2 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {loading ? "Analyzing..." : isUnchanged ? "Analyzed" : "Analyze Candidate Fit"}
          </button>
        </div>

        {loading && (
          <div className="mt-4 grid gap-2 rounded-lg border border-ledger-ink/12 bg-ledger-low p-3 sm:grid-cols-3">
            {STEPS.map((label, idx) => (
              <div
                key={label}
                className={`flex items-center gap-2 font-mono text-xs ${
                  idx <= stepIdx ? "font-semibold text-ledger-ink" : "text-ledger-muted/60"
                }`}
              >
                {idx < stepIdx ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-ledger-verified-ink" />
                ) : idx === stepIdx ? (
                  <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-ledger-gold-ink" />
                ) : (
                  <span className="h-3.5 w-3.5 shrink-0 rounded-full border border-ledger-outline" />
                )}
                <span>{label}</span>
              </div>
            ))}
          </div>
        )}

        {errorMsg && (
          <div className="mt-4 rounded-lg border border-ledger-error/25 bg-ledger-error-bg p-3 text-xs text-ledger-error-ink">
            {errorMsg}
          </div>
        )}
      </div>

      {/* Assessment Report */}
      {result && (
        <div className="space-y-6 rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-ledger-ink/10 pb-4">
            <div>
              <span className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
                Role Assessment Brief
              </span>
              <h3 className="mt-1 text-lg font-semibold text-ledger-ink">{result.role_title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-ledger-muted">
                {result.overall_summary}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopyMarkdown()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-surface px-3 py-1.5 text-xs font-medium text-ledger-ink transition hover:bg-ledger-low"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-ledger-verified-ink" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Copied" : "Copy Markdown Brief"}
              </button>
              <button
                type="button"
                onClick={handleDownloadMarkdown}
                className="inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-surface px-3 py-1.5 text-xs font-medium text-ledger-ink transition hover:bg-ledger-low"
              >
                <Download className="h-3.5 w-3.5" />
                Download .md
              </button>
            </div>
          </div>

          {result.strong_evidence.length > 0 && (
            <section className="space-y-2.5">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-wider text-ledger-verified-ink">
                Strong Evidence ({result.strong_evidence.length})
              </h4>
              <div className="space-y-2.5">
                {result.strong_evidence.map((item, idx) => (
                  <div
                    key={`${item.requirement}-${idx}`}
                    className="rounded-lg border border-ledger-ink/12 border-l-4 border-l-ledger-verified-ink bg-ledger-verified p-4"
                  >
                    <div className="text-sm font-semibold text-ledger-ink">{item.requirement}</div>
                    <p className="mt-1 text-sm text-ledger-ink/90">{item.explanation}</p>
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {item.citations.map((cite, cIdx) => (
                        <button
                          key={`${cite.chunk_id}-${cIdx}`}
                          type="button"
                          onClick={() => openCitationRef(cite, cIdx)}
                          className="rounded border border-ledger-ink/15 bg-ledger-surface px-2 py-0.5 font-mono text-xs font-medium text-ledger-ink transition hover:bg-ledger-gold/40"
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
            <section className="space-y-2.5">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-wider text-ledger-warn">
                Partial Evidence ({result.partial_evidence.length})
              </h4>
              <div className="space-y-2.5">
                {result.partial_evidence.map((item, idx) => (
                  <div
                    key={`${item.requirement}-${idx}`}
                    className="rounded-lg border border-ledger-warn/25 border-l-4 border-l-ledger-warn bg-ledger-warn/10 p-4"
                  >
                    <div className="text-sm font-semibold text-ledger-ink">{item.requirement}</div>
                    <p className="mt-1 text-sm text-ledger-ink/90">{item.explanation}</p>
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {item.citations.map((cite, cIdx) => (
                        <button
                          key={`${cite.chunk_id}-${cIdx}`}
                          type="button"
                          onClick={() => openCitationRef(cite, cIdx)}
                          className="rounded border border-ledger-warn/30 bg-ledger-surface px-2 py-0.5 font-mono text-xs font-medium text-ledger-ink transition hover:bg-ledger-gold/40"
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
            <section className="space-y-2.5">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-wider text-ledger-error">
                Missing / Unverified Gaps ({result.missing_gaps.length})
              </h4>
              <div className="space-y-2">
                {result.missing_gaps.map((gap, idx) => (
                  <div
                    key={`${gap.requirement}-${idx}`}
                    className="flex items-start gap-2.5 rounded-lg border border-ledger-error/20 border-l-4 border-l-ledger-error bg-ledger-error-bg/35 p-3.5 text-sm"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-ledger-error" />
                    <div>
                      <span className="font-semibold text-ledger-ink">{gap.requirement}:</span>{" "}
                      <span className="text-ledger-muted">{gap.reason_missing}</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {result.interview_questions.length > 0 && (
            <section className="space-y-2.5">
              <h4 className="font-mono text-xs font-semibold uppercase tracking-wider text-ledger-muted">
                Tailored Interview Questions
              </h4>
              <div className="space-y-3">
                {result.interview_questions.map((q, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-ledger-ink/12 bg-ledger-canvas p-4"
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px] uppercase tracking-wider text-ledger-muted">
                      <span>Anchor: {q.anchored_project_or_paper}</span>
                      <span className="rounded bg-ledger-sage px-1.5 py-0.5 text-ledger-sage-ink">
                        {String(idx + 1).padStart(2, "0")}
                      </span>
                    </div>
                    <p className="mt-1.5 text-sm font-semibold text-ledger-ink">{q.question}</p>
                    <p className="mt-2 rounded bg-ledger-low px-3 py-2 text-xs leading-relaxed text-ledger-muted">
                      <span className="font-semibold text-ledger-ink">What to listen for:</span>{" "}
                      {q.what_to_listen_for}
                    </p>
                    {q.citations.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {q.citations.map((cite, cIdx) => (
                          <button
                            key={`${cite.chunk_id}-${cIdx}`}
                            type="button"
                            onClick={() => openCitationRef(cite, cIdx)}
                            className="rounded border border-ledger-ink/12 bg-ledger-surface px-2 py-0.5 font-mono text-xs font-medium text-ledger-ink hover:bg-ledger-gold/40"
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
