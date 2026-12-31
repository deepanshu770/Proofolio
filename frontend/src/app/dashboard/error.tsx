"use client";

import { useEffect } from "react";

import { BackendUnavailableView } from "@/components/BackendUnavailableView";
import { ErrorCard } from "@/components/ErrorCard";
import { isBackendUnavailableError } from "@/lib/backend";

export default function DashboardError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Dashboard route error:", error);
  }, [error]);

  if (isBackendUnavailableError(error)) {
    return <BackendUnavailableView currentPath="/dashboard" onRetry={reset} />;
  }

  return (
    <ErrorCard
      title="Candidate Studio unavailable"
      message="Unable to load your Candidate Studio right now. Please verify your connection and retry."
      onRetry={reset}
    />
  );
}
