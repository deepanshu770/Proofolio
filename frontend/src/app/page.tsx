import Link from "next/link";
import { ArrowRight, CheckCircle2, FileSearch, Github, ShieldCheck } from "lucide-react";

import { auth, signIn, signOut } from "@/auth";

export default async function HomePage() {
  const session = await auth();

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight text-slate-900">
            <ShieldCheck className="h-5 w-5 text-emerald-600" />
            <span>ProofFolio</span>
          </Link>

          <nav className="flex items-center gap-4 text-sm">
            <Link
              href="/demo"
              className="font-medium text-slate-600 transition hover:text-slate-900"
            >
              Sample Portfolio
            </Link>
            {session?.user ? (
              <Link
                href="/dashboard"
                className="rounded-lg bg-slate-900 px-3.5 py-1.5 font-medium text-white transition hover:bg-slate-800"
              >
                Dashboard
              </Link>
            ) : (
              <form
                action={async () => {
                  "use server";
                  await signIn("github", { redirectTo: "/dashboard" });
                }}
              >
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 font-medium text-white transition hover:bg-slate-800"
                >
                  <Github className="h-4 w-4" />
                  Sign in
                </button>
              </form>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-16">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
            Zero-hallucination citation engine • Built for engineering recruiters
          </div>

          <h1 className="mt-6 text-4xl font-semibold tracking-tight text-slate-950 sm:text-5xl">
            Every claim backed by your resume, GitHub docs, and papers.
          </h1>

          <p className="mt-4 text-base leading-relaxed text-slate-600 sm:text-lg">
            ProofFolio turns your Resume PDF, technical writeups, and repository Markdown into a
            fluff-free portfolio where recruiters verify your work via citation-grounded RAG chat
            and an automated Job Description Fit Matrix.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-3">
            {session?.user ? (
              <>
                <Link
                  href="/dashboard"
                  className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-slate-800"
                >
                  Open Candidate Dashboard
                  <ArrowRight className="h-4 w-4" />
                </Link>
                {session.slug && (
                  <Link
                    href={`/u/${session.slug}`}
                    className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-800 transition hover:bg-slate-100"
                  >
                    View /u/{session.slug}
                  </Link>
                )}
                <form
                  action={async () => {
                    "use server";
                    await signOut();
                  }}
                >
                  <button
                    type="submit"
                    className="rounded-lg px-3 py-2.5 text-sm font-medium text-slate-600 transition hover:text-slate-900"
                  >
                    Sign out
                  </button>
                </form>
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
                    className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-slate-800"
                  >
                    <Github className="h-4 w-4" />
                    Sign in with GitHub
                  </button>
                </form>
                <Link
                  href="/demo"
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-800 transition hover:bg-slate-100"
                >
                  <FileSearch className="h-4 w-4 text-slate-600" />
                  Explore Sample Portfolio
                </Link>
              </>
            )}
          </div>
        </div>

        <section className="mt-16 grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              Structured Portfolio JSON
            </div>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Upload your Resume PDF once. ProofFolio extracts a clean, scannable timeline of
              experience, skills, and projects you control.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              Clickable Citation Drawer
            </div>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Hybrid pgvector + BM25 retrieval grounds every answer with inline [C1] badges linked
              to exact PDF pages or GitHub Markdown sections.
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              Agentic JD Fit Matrix
            </div>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Recruiters paste any Job Description to get verified evidence, honest gap analysis,
              and tailored interview questions in seconds.
            </p>
          </div>
        </section>
      </main>
    </div>
  );
}
