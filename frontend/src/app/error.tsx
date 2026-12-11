"use client";

import { useEffect } from "react";

import { ErrorCard } from "@/components/ErrorCard";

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

  return (
    <ErrorCard
      title="Unable to load page"
      message="We encountered an unexpected error while rendering this page. Please retry."
      onRetry={reset}
    />
  );
}
