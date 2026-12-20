import Link from "next/link";
import { ShieldAlert } from "lucide-react";

import { EditorialFooter } from "@/components/EditorialFooter";
import { EditorialHeader } from "@/components/EditorialHeader";

export default function PortfolioNotFound() {
  return (
    <div className="flex min-h-screen flex-col bg-[var(--paper)] text-[var(--ink)]">
      <EditorialHeader maxWidth="workspace" />

      <div className="hatch relative flex flex-1 items-center justify-center px-4 py-16 sm:px-6">
        <main className="relative z-10 w-full max-w-lg rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-8 text-center sm:p-10">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-[var(--rule)] bg-[var(--surface-low)]">
            <ShieldAlert className="h-5 w-5 text-[var(--soft)]" aria-hidden="true" />
          </div>
          <h1 className="mt-5 font-serif text-3xl font-normal tracking-[-0.02em] text-[var(--ink)]">
            Portfolio unavailable
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-[var(--soft)]">
            This portfolio either does not exist or is currently set to Draft mode by the
            candidate.
          </p>
          <Link href="/" className="btn-pill-ink mt-7 px-5 py-2.5 text-sm">
            Back to ProofFolio
          </Link>
        </main>
      </div>

      <EditorialFooter />
    </div>
  );
}
