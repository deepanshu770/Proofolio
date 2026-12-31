"use client";

import { useEffect } from "react";

import { BackendUnavailableView } from "@/components/BackendUnavailableView";
import { ErrorCard } from "@/components/ErrorCard";
import { isBackendUnavailableError } from "@/lib/backend";

export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Unhandled app route error:", error);
  }, [error]);

  if (isBackendUnavailableError(error)) {
    return <BackendUnavailableView onRetry={reset} />;
  }

  return (
    <ErrorCard
      title="Unable to load page"
      message="We encountered an unexpected error while rendering this page. Please retry."
      onRetry={reset}
    />
  );
}
