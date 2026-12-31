"use client";

import { useEffect } from "react";

import { BackendUnavailableView } from "@/components/BackendUnavailableView";
import { ErrorCard } from "@/components/ErrorCard";
import { isBackendUnavailableError } from "@/lib/backend";

export default function PublicPortfolioError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Public portfolio route error:", error);
  }, [error]);

  if (isBackendUnavailableError(error)) {
    return <BackendUnavailableView onRetry={reset} />;
  }

  return (
    <ErrorCard
      title="Portfolio temporarily unavailable"
      message="We could not load this engineering portfolio right now. Please try again shortly."
      onRetry={reset}
    />
  );
}
