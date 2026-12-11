"use client";

import { useEffect } from "react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Global root error boundary triggered:", error);
  }, [error]);

  return (
    <html lang="en">
      <body className="flex min-h-screen items-center justify-center bg-[#f8f9fa] px-6 font-sans text-[#1b1b1e]">
        <div
          role="alert"
          className="w-full max-w-md rounded-xl border border-[#ba1a1a]/25 bg-white p-8 text-center"
        >
          <h1 className="text-lg font-semibold">Application Error</h1>
          <p className="mt-2 text-sm text-[#57595e]">
            ProofFolio hit an unexpected error. Please reload or try again.
          </p>
          <button
            type="button"
            onClick={reset}
            className="mt-6 rounded-lg border border-[#1b1b1e]/15 bg-[#f4d35e] px-4 py-2 text-xs font-semibold text-[#1b1b1e]"
          >
            Try again
          </button>
        </div>
      </body>
    </html>
  );
}
