"use client";

import { useEffect } from "react";

import { ErrorCard } from "@/components/ErrorCard";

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

  return (
    <ErrorCard
      title="Candidate Studio unavailable"
      message="Unable to load your Candidate Studio right now. Please verify your connection and retry."
      onRetry={reset}
    />
  );
}
