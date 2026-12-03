import Link from "next/link";
import { ShieldAlert } from "lucide-react";

export default function PortfolioNotFound() {
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center px-6">
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center">
        <ShieldAlert className="mx-auto h-8 w-8 text-slate-400" />
        <h1 className="mt-4 text-lg font-semibold text-slate-900">Portfolio unavailable</h1>
        <p className="mt-2 text-sm text-slate-600">
          This portfolio either does not exist or is currently set to Draft mode by the candidate.
        </p>
        <Link
          href="/"
          className="mt-6 inline-block rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white transition hover:bg-slate-800"
        >
          Back to ProofFolio
        </Link>
      </div>
    </main>
  );
}
