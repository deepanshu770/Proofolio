import Link from "next/link";
import { ShieldAlert } from "lucide-react";

export default function PortfolioNotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center bg-ledger-canvas px-6">
      <div className="rounded-xl border border-ledger-ink/12 bg-ledger-surface p-8 text-center">
        <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-lg border border-ledger-ink/12 bg-ledger-low">
          <ShieldAlert className="h-5 w-5 text-ledger-muted" />
        </div>
        <h1 className="mt-4 text-lg font-semibold tracking-tight text-ledger-ink">
          Portfolio unavailable
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-ledger-muted">
          This portfolio either does not exist or is currently set to Draft mode by the candidate.
        </p>
        <Link
          href="/"
          className="mt-6 inline-block rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
        >
          Back to ProofFolio
        </Link>
      </div>
    </main>
  );
}
