"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, CloudOff, RotateCcw, ServerCrash } from "lucide-react";

import { EditorialHeader } from "@/components/EditorialHeader";

export interface BackendUnavailableViewProps {
  currentPath?: string;
  onRetry?: () => void;
  showHomeLink?: boolean;
}

export function BackendUnavailableView({
  currentPath,
  onRetry,
  showHomeLink = true,
}: BackendUnavailableViewProps) {
  const router = useRouter();
  const [retrying, setRetrying] = useState(false);

  const handleRetry = () => {
    setRetrying(true);
    if (onRetry) {
      onRetry();
      window.setTimeout(() => setRetrying(false), 1200);
      return;
    }
    router.refresh();
    window.setTimeout(() => {
      window.location.reload();
    }, 150);
  };

  return (
    <div className="flex min-h-screen flex-col bg-[var(--paper)] text-[var(--ink)]">
      <EditorialHeader
        maxWidth="workspace"
        navLinks={[{ href: "/demo", label: "Interactive Demo" }]}
      />

      <div className="hatch relative flex flex-1 items-center justify-center px-4 py-14 sm:px-6">
        <main
          role="alert"
          aria-live="polite"
          className="relative z-10 w-full max-w-2xl rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-7 shadow-xs sm:p-10"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="inline-flex items-center gap-2 rounded-full border border-[color-mix(in_srgb,var(--warn-ink)_30%,transparent)] bg-[color-mix(in_srgb,var(--accent-gold)_16%,var(--card))] px-3 py-1 font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--warn-ink)]">
              <span
                className="h-1.5 w-1.5 rounded-full bg-[var(--warn-ink)]"
                aria-hidden="true"
              />
              Service Paused · Free Credits Exhausted
            </span>

            <span className="font-mono text-[11px] tabular-nums text-[var(--soft)]">
              HTTP 503 · API UNREACHABLE
            </span>
          </div>

          <div className="mt-6 flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-[color-mix(in_srgb,var(--error-ink)_25%,transparent)] bg-[var(--error-bg)] text-[var(--error-ink)]">
              <CloudOff className="h-5 w-5" aria-hidden="true" />
            </div>

            <div className="min-w-0">
              <h1 className="editorial-serif text-3xl leading-[1.12] tracking-[-0.02em] text-[var(--ink)] sm:text-[2.25rem]">
                Backend is temporarily unavailable.
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-[var(--soft)] sm:text-[15px]">
                ProofFolio&apos;s frontend is online, but the backend API server could not be
                reached because the free-tier hosting credits have run out or the compute
                instance is currently offline.
              </p>
            </div>
          </div>

          <div className="mt-7 overflow-hidden rounded-xl border border-[var(--rule)] bg-[var(--surface-low)]">
            <div className="flex items-center justify-between border-b border-[var(--rule)] px-4 py-2.5">
              <span className="inline-flex items-center gap-2 font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[var(--soft)]">
                <ServerCrash className="h-3.5 w-3.5" aria-hidden="true" />
                Live Connection Diagnostics
              </span>
              <span className="font-mono text-[10px] text-[var(--soft)]">
                {currentPath || "/"}
              </span>
            </div>

            <dl className="divide-y divide-[var(--rule)] font-mono text-xs">
              <div className="flex items-center justify-between gap-4 px-4 py-2.5">
                <dt className="text-[var(--soft)]">Frontend Edge</dt>
                <dd className="inline-flex items-center gap-1.5 font-medium text-[var(--verified-ink)]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[var(--verified-ink)]" />
                  Online
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-4 py-2.5">
                <dt className="text-[var(--soft)]">Backend API</dt>
                <dd className="inline-flex items-center gap-1.5 font-medium text-[var(--error-ink)]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[var(--error-ink)]" />
                  Unreachable
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4 px-4 py-2.5">
                <dt className="text-[var(--soft)]">Reason</dt>
                <dd className="text-right text-[var(--ink)]">
                  Free hosting credit exhausted
                </dd>
              </div>
            </dl>
          </div>

          <div className="mt-7 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={handleRetry}
              disabled={retrying}
              className="btn-pill-gold px-5 py-2.5 text-xs font-semibold disabled:opacity-60"
            >
              <RotateCcw className={`h-3.5 w-3.5 ${retrying ? "animate-spin" : ""}`} />
              {retrying ? "Checking backend..." : "Retry connection"}
            </button>

            <Link href="/demo" className="btn-pill-ink px-5 py-2.5 text-xs">
              Explore Interactive Demo
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>

            {showHomeLink && currentPath !== "/" && (
              <Link href="/" className="btn-pill-line px-4 py-2.5 text-xs">
                Back to Home
              </Link>
            )}
          </div>

          <p className="mt-6 border-t border-[var(--rule)] pt-4 font-mono text-[11px] leading-relaxed text-[var(--soft)]">
            Live RAG Q&amp;A, JD Fit analysis, and Candidate Studio require an active backend
            instance. The static sample portfolio at{" "}
            <Link href="/demo" className="text-[var(--ink)] underline underline-offset-4">
              /demo
            </Link>{" "}
            remains available offline.
          </p>
        </main>
      </div>
    </div>
  );
}
