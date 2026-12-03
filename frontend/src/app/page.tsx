import { Github, ShieldCheck } from "lucide-react";

import { auth, signIn, signOut } from "@/auth";

export default async function HomePage() {
  const session = await auth();

  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center px-6 py-16">
      <div className="rounded-2xl border border-zinc-800 bg-zinc-900/70 p-8 shadow-xl">
        <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
          <ShieldCheck className="h-3.5 w-3.5" />
          ProofFolio • Citation-Grounded AI Portfolio
        </div>
        <h1 className="text-3xl font-semibold tracking-tight text-white">
          Evidence-first engineering portfolios.
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-zinc-400">
          Sign in with GitHub to connect your repositories, upload your resume and technical
          documents, and publish a recruiter-ready portfolio.
        </p>

        <div className="mt-8">
          {session?.user ? (
            <div className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-950/60 p-4">
              <div className="text-sm text-zinc-300">
                Signed in as <span className="font-medium text-white">{session.user.name ?? session.user.email}</span>
              </div>
              <div className="text-xs text-zinc-400">
                Portfolio slug: <code className="text-emerald-300">/u/{session.slug ?? "pending"}</code>
              </div>
              <form
                action={async () => {
                  "use server";
                  await signOut();
                }}
              >
                <button
                  type="submit"
                  className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-100 transition hover:bg-zinc-700"
                >
                  Sign out
                </button>
              </form>
            </div>
          ) : (
            <form
              action={async () => {
                "use server";
                await signIn("github");
              }}
            >
              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-lg bg-white px-5 py-2.5 text-sm font-medium text-zinc-950 transition hover:bg-zinc-200"
              >
                <Github className="h-4 w-4" />
                Sign in with GitHub
              </button>
            </form>
          )}
        </div>
      </div>
    </main>
  );
}
