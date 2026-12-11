"use client";

import Link from "next/link";
import { AlertTriangle, RotateCcw } from "lucide-react";

interface ErrorCardProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
  homeHref?: string;
  homeLabel?: string;
}

export function ErrorCard({
  title = "Something went wrong",
  message = "An unexpected error occurred while loading this view. Please try again.",
  onRetry,
  homeHref = "/",
  homeLabel = "Back to Home",
}: ErrorCardProps) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-ledger-canvas px-6 py-12 text-ledger-ink">
      <div
        role="alert"
        className="w-full max-w-md rounded-xl border border-ledger-error/25 bg-ledger-surface p-8 text-center shadow-xs"
      >
        <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-lg border border-ledger-error/25 bg-ledger-error-bg text-ledger-error-ink">
          <AlertTriangle className="h-5 w-5" />
        </div>
        <h1 className="mt-4 text-lg font-semibold tracking-tight text-ledger-ink">{title}</h1>
        <p className="mt-2 text-sm leading-relaxed text-ledger-muted">{message}</p>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Try again
            </button>
          )}
          <Link
            href={homeHref}
            className="inline-flex items-center rounded-lg border border-ledger-ink/15 bg-ledger-surface px-4 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-low"
          >
            {homeLabel}
          </Link>
        </div>
      </div>
    </main>
  );
}
