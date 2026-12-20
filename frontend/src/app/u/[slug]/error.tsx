"use client";

import { useEffect } from "react";

import { ErrorCard } from "@/components/ErrorCard";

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

  return (
    <ErrorCard
      title="Portfolio temporarily unavailable"
      message="We could not load this engineering portfolio right now. Please try again shortly."
      onRetry={reset}
    />
  );
}
