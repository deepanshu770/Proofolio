import Link from "next/link";
import { ArrowRight, CheckCircle2, FileSearch, ShieldCheck } from "lucide-react";

import { signIn, signOut } from "@/auth";
import { GitHubIcon } from "@/components/BrandIcons";
import { getServerSession } from "@/lib/session";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const session = await getServerSession();

  return (
    <div className="min-h-screen bg-ledger-canvas text-ledger-ink">
      {/* Top Ledger Bar */}
      <header className="sticky top-0 z-30 border-b border-ledger-ink/10 bg-ledger-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <Link href="/" className="flex items-center gap-2.5 font-semibold tracking-tight text-ledger-ink">
            <span className="flex h-7 w-7 items-center justify-center rounded-md border border-ledger-ink/15 bg-ledger-gold text-ledger-ink">
              <ShieldCheck className="h-4 w-4" />
            </span>
            <span className="text-base font-semibold">ProofFolio</span>
            <span className="hidden rounded border border-ledger-ink/15 bg-ledger-low px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-ledger-muted sm:inline-block">
              v2 Ledger
            </span>
          </Link>

          <nav className="flex items-center gap-4 text-sm">
            <Link
              href="/demo"
              className="font-mono text-xs font-medium uppercase tracking-wider text-ledger-muted transition hover:text-ledger-ink"
            >
              Sample Portfolio
            </Link>
            {session?.user ? (
              <div className="flex items-center gap-2.5">
                {session.isDevBypass && (
                  <span className="hidden rounded border border-ledger-ink/15 bg-ledger-low px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-ledger-muted sm:inline-block">
                    Dev Auth Bypass
                  </span>
                )}
                <Link
                  href="/dashboard"
                  className="rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
                >
                  Dashboard
                </Link>
              </div>
            ) : (
              <form
                action={async () => {
                  "use server";
                  await signIn("github", { redirectTo: "/dashboard" });
                }}
              >
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-4 py-2 text-xs font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
                >
                  <GitHubIcon className="h-3.5 w-3.5" />
                  Sign in with GitHub
                </button>
              </form>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-14 sm:py-20">
        {/* Hero */}
        <div className="max-w-4xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-ledger-ink/15 bg-ledger-verified px-3 py-1 font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-verified-ink">
            <span className="h-1.5 w-1.5 rounded-full bg-ledger-verified-ink" />
            Zero-Hallucination Citation Engine • Built for Tech Leads & Recruiters
          </div>

          <h1 className="mt-6 text-4xl font-semibold leading-tight tracking-[-0.02em] text-ledger-ink sm:text-5xl">
            Stop guessing from static PDFs. Interrogate real commits, papers, and architecture.
          </h1>

          <p className="mt-5 max-w-2xl text-base leading-relaxed text-ledger-muted sm:text-lg">
            ProofFolio indexes your Resume PDF, GitHub Markdown docs, and research papers into a
            verifiable engineering ledger—every claim links inline to source excerpts, and every
            Job Description gets an honest Fit & Gap brief.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-3">
            {session?.user ? (
              <>
                <Link
                  href="/dashboard"
                  className="inline-flex items-center gap-2 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-5 py-2.5 text-sm font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
                >
                  Open Candidate Dashboard
                  <ArrowRight className="h-4 w-4" />
                </Link>
                {session.slug && (
                  <Link
                    href={`/u/${session.slug}`}
                    className="inline-flex items-center gap-2 rounded-lg border border-ledger-ink/15 bg-ledger-surface px-4 py-2.5 font-mono text-xs font-medium text-ledger-ink transition hover:bg-ledger-low"
                  >
                    /u/{session.slug}
                  </Link>
                )}
                {session.isDevBypass ? (
                  <span className="inline-flex items-center rounded-md border border-ledger-ink/15 bg-ledger-low px-2.5 py-1 font-mono text-[11px] font-medium text-ledger-muted">
                    Dev Auth Bypass
                  </span>
                ) : (
                  <form
                    action={async () => {
                      "use server";
                      await signOut();
                    }}
                  >
                    <button
                      type="submit"
                      className="rounded-lg px-3 py-2.5 text-sm font-medium text-ledger-muted transition hover:text-ledger-ink"
                    >
                      Sign out
                    </button>
                  </form>
                )}
              </>
            ) : (
              <>
                <form
                  action={async () => {
                    "use server";
                    await signIn("github", { redirectTo: "/dashboard" });
                  }}
                >
                  <button
                    type="submit"
                    className="inline-flex items-center gap-2 rounded-lg border border-ledger-ink/15 bg-ledger-gold px-5 py-2.5 text-sm font-semibold text-ledger-ink transition hover:bg-ledger-gold-hover"
                  >
                    <GitHubIcon className="h-4 w-4" />
                    Sign in with GitHub
                  </button>
                </form>
                <Link
                  href="/demo"
                  className="inline-flex items-center gap-2 rounded-lg border border-ledger-ink/15 bg-ledger-surface px-5 py-2.5 text-sm font-medium text-ledger-ink transition hover:bg-ledger-low"
                >
                  <FileSearch className="h-4 w-4 text-ledger-muted" />
                  Explore Sample Portfolio
                  <ArrowRight className="h-4 w-4 text-ledger-muted" />
                </Link>
              </>
            )}
          </div>
        </div>

        {/* Live Evidence Preview Ledger */}
        <section className="mt-14 overflow-hidden rounded-xl border border-ledger-ink/12 bg-ledger-surface">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ledger-ink/10 bg-ledger-low px-5 py-3">
            <span className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
              Evidence Verification Ledger • Live Flow
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-ledger-ink/15 bg-ledger-verified px-2.5 py-0.5 font-mono text-[11px] font-medium text-ledger-verified-ink">
              <CheckCircle2 className="h-3 w-3" />
              Strict SQL candidate_id Isolation
            </span>
          </div>

          <div className="grid divide-y divide-ledger-ink/10 lg:grid-cols-2 lg:divide-x lg:divide-y-0">
            <div className="p-6">
              <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
                Recruiter Query (Hybrid RAG)
              </div>
              <div className="mt-3 rounded-lg bg-ledger-ink px-4 py-3 text-sm text-ledger-canvas">
                How did the candidate keep p95 retrieval latency at 34ms across 42M chunks?
              </div>
              <div className="mt-4 rounded-lg border border-ledger-ink/10 bg-ledger-canvas p-4 text-sm leading-relaxed text-ledger-ink">
                Partition-aligned staging tables with{" "}
                <code className="rounded bg-ledger-mid px-1 py-0.5 font-mono text-xs">
                  maintenance_work_mem=2GB
                </code>{" "}
                prevented WAL amplification, while an{" "}
                <code className="rounded bg-ledger-mid px-1 py-0.5 font-mono text-xs">
                  index_version
                </code>{" "}
                Redis counter kept reads lock-free at{" "}
                <strong className="font-semibold">34ms p95</strong>.
                <div className="mt-2.5 flex flex-wrap gap-2">
                  <span className="inline-flex items-center rounded border border-ledger-gold-ink/30 bg-ledger-gold/40 px-2 py-0.5 font-mono text-xs font-semibold text-ledger-ink">
                    [C1] Career Insight
                  </span>
                  <span className="inline-flex items-center rounded border border-ledger-gold-ink/30 bg-ledger-gold/40 px-2 py-0.5 font-mono text-xs font-semibold text-ledger-ink">
                    [C2] GitHub: vectorpulse
                  </span>
                </div>
              </div>
            </div>

            <div className="bg-ledger-low/50 p-6">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[11px] font-medium uppercase tracking-wider text-ledger-muted">
                  Citation Inspector Excerpt
                </span>
                <span className="rounded border border-ledger-ink/15 bg-ledger-gold px-2 py-0.5 font-mono text-xs font-semibold text-ledger-ink">
                  [C1]
                </span>
              </div>
              <div className="mt-3 rounded-lg border border-ledger-ink/12 border-l-4 border-l-ledger-gold bg-ledger-surface p-4">
                <div className="font-mono text-xs font-medium text-ledger-muted">
                  Source: Career Insight • Hardest Problem
                </div>
                <blockquote className="mt-2 text-sm leading-relaxed text-ledger-ink">
                  “At Meridian Cloud Systems, concurrent batch HNSW index updates on 42M chunks
                  caused WAL amplification... tuned maintenance_work_mem to 2GB and added an
                  index_version cache-busting counter so reads stayed lock-free at 34ms p95.”
                </blockquote>
              </div>
            </div>
          </div>
        </section>

        {/* 3-Column Capability Ledger */}
        <section className="mt-10 grid gap-5 sm:grid-cols-3">
          {[
            {
              index: "01",
              title: "Structured Portfolio JSON",
              body: "Upload your Resume PDF once. ProofFolio extracts a scannable engineering timeline of roles, metrics, projects, and grouped skills you edit directly.",
            },
            {
              index: "02",
              title: "Clickable Citation Drawer",
              body: "Hybrid pgvector + PostgreSQL BM25 retrieval grounds every answer with inline [C1] badges linked to exact PDF pages or GitHub Markdown sections.",
            },
            {
              index: "03",
              title: "Agentic JD Fit Matrix",
              body: "Recruiters paste any Job Description to get concise Strong/Partial evidence citations, honest missing gaps, and anchored technical interview questions.",
            },
          ].map((card) => (
            <div
              key={card.index}
              className="rounded-lg border border-ledger-ink/12 bg-ledger-surface p-6"
            >
              <div className="flex items-center justify-between">
                <span className="rounded bg-ledger-sage px-2 py-0.5 font-mono text-xs font-medium text-ledger-sage-ink">
                  {card.index}
                </span>
                <CheckCircle2 className="h-4 w-4 text-ledger-verified-ink" />
              </div>
              <h2 className="mt-4 text-base font-semibold tracking-tight text-ledger-ink">
                {card.title}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-ledger-muted">{card.body}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
}
