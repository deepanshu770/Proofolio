export function TelemetryFigures() {
  return (
    <section
      data-section=""
      aria-label="Retrieval performance and citation integrity benchmarks"
      className="editorial-wrap py-10 sm:py-12"
    >
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
            Verified Telemetry
          </p>
          <h2 className="editorial-serif mt-2 text-3xl text-[var(--ink)] sm:text-4xl">
            Engineered for fast, provable answers.
          </h2>
        </div>
        <p className="max-w-sm text-sm leading-relaxed text-[var(--soft)]">
          Benchmarked using pgvector HNSW indexes and{" "}
          <code className="rounded bg-[var(--surface-mid)] px-1 font-mono text-xs text-[var(--ink)]">
            index_version
          </code>{" "}
          caching.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Card 1: p95 Latency */}
        <article
          data-frame=""
          className="flex flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:p-6"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-[var(--quiet)]">
                p95 Hybrid Retrieval Latency
              </span>
              <span
                data-frame=""
                className="rounded-full bg-[var(--verified-bg)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--verified-ink)]"
              >
                8.5× faster vs cold scan
              </span>
            </div>

            <div className="mt-4 flex items-baseline gap-2">
              <span
                data-count="34"
                data-count-from="290"
                className="editorial-serif tabular-nums text-5xl leading-none text-[var(--ink)] sm:text-6xl"
              >
                34
              </span>
              <span className="font-mono text-lg text-[var(--soft)]">ms</span>
            </div>

            <p className="mt-3 max-w-md text-sm leading-relaxed text-[var(--soft)]">
              Hybrid HNSW and BM25 fusion cached via Redis{" "}
              <code className="rounded bg-[var(--surface-mid)] px-1 font-mono text-xs text-[var(--ink)]">
                index_version
              </code>
              .
            </p>
          </div>

          <div data-frame="" className="mt-4 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-3.5">
            <div className="mb-2 flex items-center justify-between font-mono text-[10px] text-[var(--quiet)]">
              <span>Cold full-context scan (290 ms)</span>
              <span className="text-[var(--c-blue)]">HNSW + Redis (34 ms)</span>
            </div>
            <div data-line="" className="w-full overflow-hidden">
              <svg
                viewBox="0 0 420 112"
                className="h-24 w-full overflow-visible"
                role="img"
                aria-label="Latency comparison sparkline showing 34ms p95 hybrid retrieval against 290ms cold full-context scan"
              >
                <defs>
                  <linearGradient id="pfLatencyFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--c-blue)" stopOpacity="0.26" />
                    <stop offset="100%" stopColor="var(--c-blue)" stopOpacity="0.02" />
                  </linearGradient>
                </defs>

                {/* Subtle grid lines */}
                <line
                  x1="0"
                  y1="20"
                  x2="420"
                  y2="20"
                  stroke="var(--rule)"
                  strokeDasharray="4 4"
                />
                <line
                  x1="0"
                  y1="56"
                  x2="420"
                  y2="56"
                  stroke="var(--rule)"
                  strokeDasharray="4 4"
                />
                <line x1="0" y1="92" x2="420" y2="92" stroke="var(--rule)" />

                {/* Cold scan reference line */}
                <path
                  d="M 8 28 L 112 24 L 210 20 L 310 17 L 412 14"
                  fill="none"
                  stroke="var(--quiet)"
                  strokeWidth="1.5"
                  strokeDasharray="5 4"
                  opacity="0.7"
                />

                {/* Area fill fades in after draw */}
                <path
                  className="chart-area"
                  d="M 8 86 L 78 83 L 154 79 L 228 76 L 306 72 L 368 68 L 412 64 L 412 92 L 8 92 Z"
                  fill="url(#pfLatencyFill)"
                />

                {/* Primary hybrid curve */}
                <path
                  d="M 8 86 L 78 83 L 154 79 L 228 76 L 306 72 L 368 68 L 412 64"
                  fill="none"
                  stroke="var(--c-blue)"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />

                <circle cx="306" cy="72" r="4" fill="var(--paper)" stroke="var(--c-blue)" strokeWidth="2" />
                <text
                  x="8"
                  y="107"
                  fill="var(--quiet)"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                >
                  P50
                </text>
                <text
                  x="150"
                  y="107"
                  fill="var(--quiet)"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                >
                  P75
                </text>
                <text
                  x="296"
                  y="107"
                  fill="var(--ink)"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                  fontWeight="600"
                >
                  P95
                </text>
                <text
                  x="394"
                  y="107"
                  fill="var(--quiet)"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                >
                  P99
                </text>
              </svg>
            </div>
          </div>
        </article>

        {/* Card 2: Chunk-Grounded Citations */}
        <article
          data-frame=""
          className="flex flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:p-6"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-[var(--quiet)]">
                Chunk-Grounded Citations
              </span>
              <span
                data-frame=""
                className="rounded-full bg-[color-mix(in_srgb,var(--accent-gold)_35%,transparent)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--accent-gold-ink)]"
              >
                Zero fabricated claims
              </span>
            </div>

            <div className="mt-4 flex items-baseline gap-1">
              <span
                data-count="100"
                data-count-from="0"
                className="editorial-serif tabular-nums text-5xl leading-none text-[var(--ink)] sm:text-6xl"
              >
                100
              </span>
              <span className="font-mono text-lg text-[var(--soft)]">%</span>
            </div>

            <p className="mt-3 max-w-md text-sm leading-relaxed text-[var(--soft)]">
              Every claim cites a retrieved{" "}
              <code className="rounded bg-[var(--surface-mid)] px-1 font-mono text-xs text-[var(--ink)]">
                chunk_id
              </code>{" "}
              or cleanly refuses.
            </p>
          </div>

          <div data-frame="" className="mt-4 space-y-3 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4">
            {[
              {
                label: "Chunk-Backed",
                value: "100%",
                width: "100%",
                color: "var(--c-green)",
              },
              {
                label: "Injection Sanitized",
                value: "100%",
                width: "100%",
                color: "var(--c-ochre)",
              },
              {
                label: "Tenant-Isolated",
                value: "100%",
                width: "100%",
                color: "var(--c-blue)",
              },
            ].map((bar) => (
              <div key={bar.label}>
                <div className="mb-1.5 flex items-center justify-between text-xs">
                  <span className="font-medium text-[var(--ink)]">{bar.label}</span>
                  <span
                    data-count={bar.value}
                    className="font-mono text-[11px] tabular-nums text-[var(--soft)]"
                  >
                    {bar.value}
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--surface-mid)]">
                  <div
                    data-bar={bar.width}
                    className="h-full rounded-full"
                    style={{
                      width: bar.width,
                      backgroundColor: bar.color,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </article>
      </div>
    </section>
  );
}
