"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Check, CheckCircle2, Copy, Download, Loader2, Sparkles } from "lucide-react";

import { getPublicApiBaseUrl } from "@/lib/sse";
import type { CitationInfo, CitationRef, JDFitResponse } from "@/lib/types";

interface JdFitPanelProps {
  slug: string;
  onInspectCitation: (label: string, citation: CitationInfo) => void;
}

const STEPS = [
  "Extracting role requirements",
  "Retrieving parallel evidence across portfolio",
  "Synthesizing Fit & Gap Matrix",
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

  useEffect(() => {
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
    setLoading(true);
    setErrorMsg(null);
    setStepIdx(0);

    const t1 = setTimeout(() => setStepIdx(1), 900);
    const t2 = setTimeout(() => setStepIdx(2), 2400);

    try {
      const resp = await fetch(`${getPublicApiBaseUrl()}/api/public/u/${slug}/jd-fit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_description: jobDescription }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || `JD Fit analysis failed (${resp.status})`);
      }
      const data = (await resp.json()) as JDFitResponse;
      setResult(data);
      setLastAnalyzedJd(normalizedJd);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to analyze job description.");
    } finally {
      clearTimeout(t1);
      clearTimeout(t2);
      setLoading(false);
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
    await navigator.clipboard.writeText(result.markdown_export);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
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
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Job Description Fit & Gap Matrix</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Paste a job description to verify requirement coverage against indexed artifacts.
            </p>
          </div>
          <Sparkles className="h-4 w-4 text-slate-400" />
        </div>

        <textarea
          rows={6}
          value={jobDescription}
          onChange={(e) => setJobDescription(e.target.value)}
          placeholder="Paste full job description here (minimum 20 characters)..."
          className="mt-4 w-full rounded-lg border border-slate-200 bg-slate-50/50 p-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-400 focus:bg-white focus:outline-none"
        />

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-500">
            {jobDescription.length} / 15,000 chars
            {isUnchanged ? " • Edit JD to re-analyze" : ""}
          </span>
          <button
            type="button"
            onClick={() => void handleAnalyze()}
            disabled={loading || normalizedJd.length < 20 || isUnchanged}
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading && <Loader2 className="h-4 w-4 animate-spin" />}
            {loading ? "Analyzing..." : isUnchanged ? "Analyzed" : "Analyze JD Fit"}
          </button>
        </div>

        {loading && (
          <div className="mt-4 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
            {STEPS.map((label, idx) => (
              <div
                key={label}
                className={`flex items-center gap-2 text-xs ${
                  idx <= stepIdx ? "font-medium text-slate-900" : "text-slate-400"
                }`}
              >
                {idx < stepIdx ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                ) : idx === stepIdx ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-slate-700" />
                ) : (
                  <span className="h-3.5 w-3.5 rounded-full border border-slate-300" />
                )}
                <span>{label}</span>
              </div>
            ))}
          </div>
        )}

        {errorMsg && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            {errorMsg}
          </div>
        )}
      </div>

      {result && (
        <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-4">
            <div>
              <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
                Role Assessment
              </span>
              <h3 className="mt-0.5 text-lg font-semibold text-slate-900">{result.role_title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                {result.overall_summary}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopyMarkdown()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 transition hover:bg-slate-50"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Copied" : "Copy Markdown Brief"}
              </button>
              <button
                type="button"
                onClick={handleDownloadMarkdown}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 transition hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" />
                Download .md
              </button>
            </div>
          </div>

          {result.strong_evidence.length > 0 && (
            <section className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
                Strong Evidence ({result.strong_evidence.length})
              </h4>
              <div className="space-y-2.5">
                {result.strong_evidence.map((item, idx) => (
                  <div
                    key={`${item.requirement}-${idx}`}
                    className="rounded-lg border border-emerald-200 bg-emerald-50/30 p-3.5"
                  >
                    <div className="text-sm font-semibold text-slate-900">{item.requirement}</div>
                    <p className="mt-1 text-sm text-slate-700">{item.explanation}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {item.citations.map((cite, cIdx) => (
                        <button
                          key={`${cite.chunk_id}-${cIdx}`}
                          type="button"
                          onClick={() => openCitationRef(cite, cIdx)}
                          className="rounded bg-white px-2 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200 hover:bg-emerald-50"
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
              <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-700">
                Partial Evidence ({result.partial_evidence.length})
              </h4>
              <div className="space-y-2.5">
                {result.partial_evidence.map((item, idx) => (
                  <div
                    key={`${item.requirement}-${idx}`}
                    className="rounded-lg border border-amber-200 bg-amber-50/30 p-3.5"
                  >
                    <div className="text-sm font-semibold text-slate-900">{item.requirement}</div>
                    <p className="mt-1 text-sm text-slate-700">{item.explanation}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {item.citations.map((cite, cIdx) => (
                        <button
                          key={`${cite.chunk_id}-${cIdx}`}
                          type="button"
                          onClick={() => openCitationRef(cite, cIdx)}
                          className="rounded bg-white px-2 py-0.5 text-xs font-medium text-amber-800 ring-1 ring-amber-200 hover:bg-amber-50"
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
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Missing / Unverified Gaps ({result.missing_gaps.length})
              </h4>
              <div className="space-y-2">
                {result.missing_gaps.map((gap, idx) => (
                  <div
                    key={`${gap.requirement}-${idx}`}
                    className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                    <div>
                      <span className="font-medium text-slate-900">{gap.requirement}:</span>{" "}
                      <span className="text-slate-600">{gap.reason_missing}</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {result.interview_questions.length > 0 && (
            <section className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                Tailored Interview Questions
              </h4>
              <div className="space-y-3">
                {result.interview_questions.map((q, idx) => (
                  <div key={idx} className="rounded-lg border border-slate-200 p-3.5">
                    <div className="text-xs font-medium text-slate-500">
                      Anchor: {q.anchored_project_or_paper}
                    </div>
                    <p className="mt-1 text-sm font-semibold text-slate-900">{q.question}</p>
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                      <span className="font-medium text-slate-800">What to listen for:</span>{" "}
                      {q.what_to_listen_for}
                    </p>
                    {q.citations.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {q.citations.map((cite, cIdx) => (
                          <button
                            key={`${cite.chunk_id}-${cIdx}`}
                            type="button"
                            onClick={() => openCitationRef(cite, cIdx)}
                            className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 hover:bg-slate-200"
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
