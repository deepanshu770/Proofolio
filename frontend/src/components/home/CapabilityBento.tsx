import {
  CheckCircle2,
  Database,
  FileCode2,
  GitCommitHorizontal,
  Layers,
  Lock,
  ShieldAlert,
  Target,
} from "lucide-react";

export function CapabilityBento() {
  return (
    <section
      id="capabilities"
      data-section=""
      aria-label="ProofFolio architecture capabilities"
      className="editorial-wrap py-10 sm:py-12"
    >
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
            System Architecture
          </p>
          <h2 className="editorial-serif mt-2 text-3xl text-[var(--ink)] sm:text-4xl">
            Six guardrails in production code.
          </h2>
        </div>
        <p className="max-w-sm text-sm leading-relaxed text-[var(--soft)]">
          Verified from ingestion through SQL retrieval to streaming output.
        </p>
      </div>

      {/* Horizontal snap rail on narrow mobile, symmetric 3x2 grid on lg */}
      <div className="bento-rail -mx-4 flex snap-x snap-mandatory gap-4 overflow-x-auto px-4 pb-2 md:mx-0 md:grid md:grid-cols-2 md:overflow-visible md:px-0 md:pb-0 lg:grid-cols-3">
        {/* 1. Hybrid pgvector + FTS RRF */}
        <article
          data-frame=""
          className="flex min-w-[84vw] snap-center flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:min-w-[360px] md:min-w-0"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] text-[var(--c-blue)]">
                <Layers className="h-4 w-4" />
              </span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                01 • Retrieval
              </span>
            </div>
            <h3 className="mt-3 text-lg font-medium tracking-tight text-[var(--ink)]">
              Hybrid pgvector + FTS RRF
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
              768-dim HNSW cosine and tsvector branches merge with k=60, gate 0.38.
            </p>
          </div>

          <div data-frame="" className="mt-3.5 space-y-2 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3">
            <div className="flex items-center justify-between font-mono text-[10px]">
              <span className="text-[var(--c-blue)]">Dense Cosine (HNSW)</span>
              <span data-count="0.65" className="font-semibold tabular-nums text-[var(--ink)]">
                0.65
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-mid)]">
              <div
                data-bar="65%"
                className="h-full rounded-full"
                style={{ width: "65%", backgroundColor: "var(--c-blue)" }}
              />
            </div>

            <div className="flex items-center justify-between font-mono text-[10px]">
              <span className="text-[var(--c-ochre)]">Websearch FTS (OR)</span>
              <span data-count="0.35" className="font-semibold tabular-nums text-[var(--ink)]">
                0.35
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-mid)]">
              <div
                data-bar="35%"
                className="h-full rounded-full"
                style={{ width: "35%", backgroundColor: "var(--c-ochre)" }}
              />
            </div>
          </div>
        </article>

        {/* 2. Verified [C#] Citations */}
        <article
          data-frame=""
          className="flex min-w-[84vw] snap-center flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:min-w-[360px] md:min-w-0"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] text-[var(--accent-gold-ink)]">
                <FileCode2 className="h-4 w-4" />
              </span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                02 • Grounding
              </span>
            </div>
            <h3 className="mt-3 text-lg font-medium tracking-tight text-[var(--ink)]">
              Verified [C#] Citations
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
              SSE filter drops unknown IDs; minimal Markdown + clickable [C#] pills.
            </p>
          </div>

          <div data-frame="" className="mt-3.5 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3 text-xs leading-relaxed text-[var(--ink)]">
            <span data-highlight="sweep" className="px-1 py-0.5">
              “Requiring max_cosine &lt; 0.38 AND lexical_hits == 0 preserves rare acronyms.”
            </span>{" "}
            <span
              data-frame=""
              className="inline-flex items-center rounded bg-[var(--accent-gold)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#1a1a18]"
            >
              [C1]
            </span>
          </div>
        </article>

        {/* 3. 3-Step JD Fit Pipeline */}
        <article
          data-frame=""
          className="flex min-w-[84vw] snap-center flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:min-w-[360px] md:min-w-0"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] text-[var(--c-green)]">
                <Target className="h-4 w-4" />
              </span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                03 • Fit Matrix
              </span>
            </div>
            <h3 className="mt-3 text-lg font-medium tracking-tight text-[var(--ink)]">
              3-Step JD Fit Pipeline
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
              Extracts up to 9 reqs, retrieves k=3 each, demotes uncited items.
            </p>
          </div>

          <div className="mt-3.5 space-y-1.5">
            <div
              data-frame=""
              className="flex items-center justify-between rounded-lg bg-[var(--verified-bg)] px-3 py-1.5 text-xs font-medium text-[var(--verified-ink)]"
            >
              <span>Strong Evidence</span>
              <span className="font-mono text-[10px]">cited UUID</span>
            </div>
            <div
              data-frame=""
              className="flex items-center justify-between rounded-lg bg-[color-mix(in_srgb,var(--accent-gold)_30%,transparent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-gold-ink)]"
            >
              <span>Partial Match</span>
              <span className="font-mono text-[10px]">cited UUID</span>
            </div>
            <div
              data-frame=""
              className="flex items-center justify-between rounded-lg bg-[var(--surface-mid)] px-3 py-1.5 text-xs font-medium text-[var(--soft)]"
            >
              <span>Missing Gap</span>
              <span className="font-mono text-[10px]">auto-demoted</span>
            </div>
          </div>
        </article>

        {/* 4. Pre-Chunk Sanitizer */}
        <article
          data-frame=""
          className="flex min-w-[84vw] snap-center flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:min-w-[360px] md:min-w-0"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] text-[var(--c-red)]">
                <ShieldAlert className="h-4 w-4" />
              </span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                04 • Security
              </span>
            </div>
            <h3 className="mt-3 text-lg font-medium tracking-tight text-[var(--ink)]">
              Pre-Chunk Sanitizer
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
              Strips invisible Unicode, HTML comments, hidden CSS, and directives.
            </p>
          </div>

          <div
            data-frame=""
            className="mt-3.5 overflow-hidden rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3 font-mono text-[11px] leading-relaxed"
          >
            <div className="truncate text-[var(--quiet)]">
              sanitize_text(source=&quot;research_paper&quot;)
            </div>
            <div className="mt-1 truncate line-through opacity-70" style={{ color: "var(--c-red)" }}>
              [REDACTED_DIRECTIVE]
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-[var(--verified-ink)]">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">10/10 eval injections neutralized</span>
            </div>
          </div>
        </article>

        {/* 5. GitHub Repo SHA Sync */}
        <article
          data-frame=""
          className="flex min-w-[84vw] snap-center flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:min-w-[360px] md:min-w-0"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] text-[var(--c-violet)]">
                <GitCommitHorizontal className="h-4 w-4" />
              </span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                05 • Sync
              </span>
            </div>
            <h3 className="mt-3 text-lg font-medium tracking-tight text-[var(--ink)]">
              GitHub Repo SHA Sync
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
              Skips unchanged repo SHAs. Fernet-encrypted OAuth stays server-side.
            </p>
          </div>

          <ul data-frame="" className="mt-3.5 divide-y divide-[var(--rule)] rounded-xl border border-[var(--rule)] bg-[var(--paper)] font-mono text-[11px]">
            {[
              { file: "README.md", meta: "root doc", ok: true },
              { file: "docs/**/*.md", meta: "max 30 / 512 KB", ok: true },
            ].map((item) => (
              <li
                key={item.file}
                className="flex items-center justify-between gap-2 px-3 py-2"
              >
                <span className="truncate text-[var(--ink)]">{item.file}</span>
                <span className="flex shrink-0 items-center gap-2 text-[var(--quiet)]">
                  <span>{item.meta}</span>
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{
                      backgroundColor: item.ok ? "var(--c-green)" : "var(--c-ochre)",
                    }}
                    title="synced"
                  />
                </span>
              </li>
            ))}
          </ul>
        </article>

        {/* 6. Strict SQL candidate_id Isolation */}
        <article
          data-frame=""
          className="flex min-w-[84vw] snap-center flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:min-w-[360px] md:min-w-0"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--rule)] bg-[var(--surface-low)] text-[var(--c-pine)]">
                <Database className="h-4 w-4" />
              </span>
              <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
                06 • Isolation
              </span>
            </div>
            <h3 className="mt-3 text-lg font-medium tracking-tight text-[var(--ink)]">
              SQL candidate_id Isolation
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--soft)]">
              Every document, chunk, and retrieval query scopes by candidate_id.
            </p>
          </div>

          <div data-frame="" className="mt-3.5 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3 font-mono text-[11px] leading-relaxed">
            <div className="text-[var(--quiet)]">FROM chunks c JOIN documents d</div>
            <div className="mt-1 flex items-center gap-1.5 font-semibold text-[var(--ink)]">
              <Lock className="h-3 w-3 shrink-0 text-[var(--verified-ink)]" />
              <span
                data-frame=""
                className="rounded bg-[var(--verified-bg)] px-1.5 py-0.5 text-[var(--verified-ink)]"
              >
                WHERE c.candidate_id = :id
              </span>
            </div>
          </div>
        </article>
      </div>
    </section>
  );
}
