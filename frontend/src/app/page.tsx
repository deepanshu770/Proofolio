import dynamicImport from "next/dynamic";
import Link from "next/link";
import {
  ArrowRight,
  CloudCog,
  FileSearch,
  Lock,
  ShieldCheck,
} from "lucide-react";

import { signIn, signOut } from "@/auth";
import { GitHubIcon } from "@/components/BrandIcons";
import { EditorialFooter } from "@/components/EditorialFooter";
import { EditorialHeader } from "@/components/EditorialHeader";
import { CapabilityBento } from "@/components/home/CapabilityBento";
import { HomeSwarmController } from "@/components/home/HomeSwarmController";
import { TelemetryFigures } from "@/components/home/TelemetryFigures";
import { getHomeDemoConfig } from "@/lib/demo";
import { getServerSession } from "@/lib/session";

const InteractiveProofStage = dynamicImport(() =>
  import("@/components/home/InteractiveProofStage").then(
    (m) => m.InteractiveProofStage,
  ),
);

const ThemeShowcase = dynamicImport(() =>
  import("@/components/home/ThemeShowcase").then((m) => m.ThemeShowcase),
);

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const session = await getServerSession();
  const demo = getHomeDemoConfig();

  const headerRight = session?.user ? (
    <div className="flex items-center gap-2">
      {session.isDevBypass && (
        <span className="hidden rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 py-1 font-mono text-[10px] font-medium uppercase tracking-wider text-[var(--soft)] sm:inline-flex">
          Dev Auth Bypass
        </span>
      )}
      <Link href="/dashboard" data-frame="" className="btn-pill-ink px-4 py-2 text-xs">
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
      <button type="submit" data-frame="" className="btn-pill-ink px-4 py-2 text-xs">
        <GitHubIcon className="h-3.5 w-3.5" />
        <span>Sign in with GitHub</span>
      </button>
    </form>
  );

  return (
    <div className="min-h-screen bg-[var(--paper)] text-[var(--ink)]">
      <HomeSwarmController>
        <EditorialHeader
          navLinks={[
            { href: "#capabilities", label: "Capabilities" },
            { href: demo.href, label: demo.navLabel },
          ]}
          rightSlot={headerRight}
        />

        <div className="hatch">
          <main className="relative z-10">
            {/* Centered Editorial Hero */}
            <section
              data-section=""
              data-hero=""
              className="editorial-wrap py-6 text-center sm:py-8"
            >
              <div className="mx-auto max-w-4xl">
                <div
                  data-frame=""
                  className="inline-flex items-center gap-2 rounded-full border border-[var(--rule)] bg-[var(--card)] px-3.5 py-1 text-xs text-[var(--soft)]"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-[var(--verified-ink)]" />
                  <span>
                    Zero-Hallucination Citation Engine •{" "}
                    <span
                      data-highlight="sweep"
                      className="px-1 py-0.5 font-medium text-[var(--ink)]"
                    >
                      Every claim links to source chunks
                    </span>
                  </span>
                </div>

                <h1 className="editorial-serif mx-auto mt-4 max-w-4xl text-3xl leading-[1.08] tracking-[-0.025em] text-[var(--ink)] sm:text-[2.85rem]">
                  Stop guessing PDFs. Interrogate real commits and architecture.
                </h1>

                <p className="mx-auto mt-3.5 max-w-2xl text-sm leading-relaxed text-[var(--soft)] sm:text-base">
                  Turn resumes and GitHub docs into citation-backed engineering proof.
                </p>

                <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
                  {session?.user ? (
                    <>
                      <Link
                        href="/dashboard"
                        data-frame=""
                        className="btn-pill-ink px-6 py-3 text-sm"
                      >
                        Open Candidate Dashboard
                        <ArrowRight className="h-4 w-4" />
                      </Link>
                      {session.slug && (
                        <Link
                          href={`/u/${session.slug}`}
                          data-frame=""
                          className="btn-pill-line px-5 py-3 font-mono text-xs"
                        >
                          /u/{session.slug}
                        </Link>
                      )}
                      {demo.isCreatorLiveDemo && (
                        <Link
                          href={demo.href}
                          data-frame=""
                          className="btn-pill-line px-5 py-3 text-sm"
                        >
                          <FileSearch className="h-4 w-4" />
                          <span>{demo.ctaLabel}</span>
                          {demo.slugLabel ? (
                            <span className="rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2 py-0.5 font-mono text-[11px] text-[var(--soft)]">
                              {demo.slugLabel}
                            </span>
                          ) : null}
                        </Link>
                      )}
                      {session.isDevBypass ? (
                        <span
                          data-frame=""
                          className="inline-flex items-center rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-3 py-1.5 font-mono text-[11px] font-medium text-[var(--soft)]"
                        >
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
                            data-frame=""
                            className="rounded-full px-3.5 py-2.5 text-sm font-medium text-[var(--soft)] transition-colors hover:text-[var(--ink)]"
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
                          data-frame=""
                          className="btn-pill-ink px-6 py-3 text-sm"
                        >
                          <GitHubIcon className="h-4 w-4" />
                          Sign in with GitHub
                        </button>
                      </form>
                      <Link
                        href={demo.href}
                        data-frame=""
                        className="btn-pill-line px-6 py-3 text-sm"
                      >
                        <FileSearch className="h-4 w-4" />
                        <span>{demo.ctaLabel}</span>
                        {demo.slugLabel ? (
                          <span className="rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2 py-0.5 font-mono text-[11px] text-[var(--soft)]">
                            {demo.slugLabel}
                          </span>
                        ) : null}
                      </Link>
                    </>
                  )}
                </div>
              </div>

              {/* Scaled Interactive ProofFolio App Stage */}
              <div className="mx-auto mt-6 max-w-6xl sm:mt-8">
                <InteractiveProofStage />
              </div>
            </section>

            <div className="border-t border-[var(--rule)]">
              <TelemetryFigures />
            </div>

            <div className="border-t border-[var(--rule)]">
              <CapabilityBento />
            </div>

            <div className="border-t border-[var(--rule)]">
              <ThemeShowcase />
            </div>

            {/* Bottom Inverted Launch Panel */}
            <section data-section="" className="editorial-wrap border-t border-[var(--rule)] py-10 sm:py-12">
              <div
                data-frame=""
                className="launch-panel rounded-[24px] px-6 py-9 sm:px-10 sm:py-11"
              >
                <div className="grid grid-cols-1 gap-10 lg:grid-cols-[1.2fr_1fr] lg:items-end">
                  <div>
                    <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-[#a3a3a3]">
                      Launch Your Ledger
                    </p>
                    <h2 className="editorial-serif mt-3 text-3xl leading-[1.1] text-[#f7f6f1] sm:text-5xl">
                      Turn your shipping history into verifiable proof.
                    </h2>
                    <p className="mt-4 max-w-xl text-sm leading-relaxed text-[#bdbdb6] sm:text-base">
                      Connect GitHub, upload PDFs, and share citation-backed proof.
                    </p>

                    <div className="mt-8 flex flex-wrap items-center gap-3">
                      {session?.user ? (
                        <Link
                          href="/dashboard"
                          data-frame=""
                          className="btn-pill-gold px-6 py-3 text-sm"
                        >
                          Open Candidate Dashboard
                          <ArrowRight className="h-4 w-4" />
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
                            data-frame=""
                            className="btn-pill-gold px-6 py-3 text-sm"
                          >
                            <GitHubIcon className="h-4 w-4" />
                            Sign in with GitHub
                          </button>
                        </form>
                      )}
                      <Link
                        href={demo.href}
                        data-frame=""
                        className="inline-flex items-center gap-2 rounded-full border border-white/20 px-6 py-3 text-sm font-medium text-[#f7f6f1] transition-colors hover:border-white/40 hover:bg-white/5"
                      >
                        <span>{demo.ctaLabel}</span>
                        {demo.slugLabel ? (
                          <span className="font-mono text-xs text-[#f3d27a]">
                            {demo.slugLabel}
                          </span>
                        ) : null}
                        <ArrowRight className="h-4 w-4" />
                      </Link>
                    </div>
                  </div>

                  {/* Three Core Guarantees */}
                  <ul className="space-y-3 border-t border-white/10 pt-6 lg:border-l lg:border-t-0 lg:pl-10 lg:pt-0">
                    {[
                      {
                        icon: Lock,
                        title: "Multi-Tenant SQL Isolation",
                        body: "Every document, chunk, and insight query filters by candidate_id.",
                      },
                      {
                        icon: ShieldCheck,
                        title: "Zero-Hallucination Refusals",
                        body: "Missing evidence below threshold triggers an immediate, honest refusal.",
                      },
                      {
                        icon: CloudCog,
                        title: "AWS S3 / MinIO Portable",
                        body: "Uploaded PDFs stream directly to S3 with zero disk storage.",
                      },
                    ].map((item) => {
                      const Icon = item.icon;
                      return (
                        <li key={item.title} data-frame="" className="flex items-start gap-3">
                          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-white/15 bg-white/5 text-[#f3d27a]">
                            <Icon className="h-4 w-4" />
                          </span>
                          <div>
                            <div className="text-sm font-medium text-[#f7f6f1]">
                              {item.title}
                            </div>
                            <p className="mt-0.5 text-xs leading-relaxed text-[#a3a3a3]">
                              {item.body}
                            </p>
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              </div>
            </section>
          </main>
        </div>

        <EditorialFooter demoHref={demo.href} demoLabel={demo.footerLabel} />
      </HomeSwarmController>
    </div>
  );
}
