export function TelemetryFigures() {
  return (
    <section
      data-section=""
      aria-label="DeepEval hybrid RAG and guardrail evaluation results"
      className="editorial-wrap py-10 sm:py-12"
    >
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
            DeepEval 4.3.7 Report
          </p>
          <h2 className="editorial-serif mt-2 text-3xl text-[var(--ink)] sm:text-4xl">
            Measured on 60 real pipeline cases.
          </h2>
        </div>
        <p className="max-w-sm text-sm leading-relaxed text-[var(--soft)]">
          Tested on{" "}
          <code className="rounded bg-[var(--surface-mid)] px-1 font-mono text-xs text-[var(--ink)]">
            7
          </code>{" "}
          docs,{" "}
          <code className="rounded bg-[var(--surface-mid)] px-1 font-mono text-xs text-[var(--ink)]">
            411
          </code>{" "}
          chunks, and ~39.7k est. tokens.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Card 1: Answerable Quality (30 cases) */}
        <article
          data-frame=""
          className="flex flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:p-6"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-[var(--quiet)]">
                Faithfulness (30 Answerable)
              </span>
              <span
                data-frame=""
                className="rounded-full bg-[var(--verified-bg)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--verified-ink)]"
              >
                30/30 pass ≥ 0.7
              </span>
            </div>

            <div className="mt-4 flex items-baseline gap-2">
              <span
                data-count="1.00"
                data-count-from="0"
                className="editorial-serif tabular-nums text-5xl leading-none text-[var(--ink)] sm:text-6xl"
              >
                1.00
              </span>
              <span className="font-mono text-sm text-[var(--soft)]">score</span>
            </div>

            <p className="mt-3 max-w-md text-sm leading-relaxed text-[var(--soft)]">
              Every claim across all 28 answered queries came from cited chunks.
            </p>
          </div>

          <div
            data-frame=""
            className="mt-4 space-y-3 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4"
          >
            {[
              {
                label: "Answer Relevancy",
                value: "0.99",
                width: "98.9%",
                color: "var(--c-blue)",
              },
              {
                label: "Contextual Recall",
                value: "0.95",
                width: "95%",
                color: "var(--c-green)",
              },
              {
                label: "Contextual Precision",
                value: "0.89",
                width: "88.8%",
                color: "var(--c-ochre)",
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

            <div className="flex items-center justify-between border-t border-[var(--rule)] pt-2.5 font-mono text-[10px] text-[var(--quiet)]">
              <span>Answered &amp; cited: 28/30 (93.3%)</span>
              <span>Fact Corr (GEval): 0.80</span>
            </div>
          </div>
        </article>

        {/* Card 2: Safety & Guardrails (30 cases) */}
        <article
          data-frame=""
          className="flex flex-col justify-between rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-5 sm:p-6"
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] uppercase tracking-[0.06em] text-[var(--quiet)]">
                Guardrails &amp; Safety (30 Cases)
              </span>
              <span
                data-frame=""
                className="rounded-full bg-[color-mix(in_srgb,var(--accent-gold)_35%,transparent)] px-2.5 py-0.5 font-mono text-[10px] font-medium text-[var(--accent-gold-ink)]"
              >
                30/30 app checks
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
              Deterministic checks blocked unanswerable and prompt-injection cases.
            </p>
          </div>

          <div
            data-frame=""
            className="mt-4 space-y-3 rounded-xl border border-[var(--rule)] bg-[var(--paper)] p-4"
          >
            {[
              {
                label: "Unanswerable Refused",
                value: "10/10",
                width: "100%",
                color: "var(--c-green)",
              },
              {
                label: "Query Injections Blocked",
                value: "10/10",
                width: "100%",
                color: "var(--c-ochre)",
              },
              {
                label: "Doc Injections Sanitized",
                value: "10/10",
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

            <div className="flex items-center justify-between border-t border-[var(--rule)] pt-2.5 font-mono text-[10px] text-[var(--quiet)]">
              <span>Eval Suite: Deepanshu Saini</span>
              <span>7 docs • 411 chunks</span>
            </div>
          </div>
        </article>
      </div>

      {/* Honest Known Findings Strip (Symmetric 3-Column) */}
      <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
        {[
          {
            label: "2 Cautious Misses",
            detail: "A08 and A27 refused after top-5 retrieval missed target chunks.",
          },
          {
            label: "Lexical FTS Upgraded",
            detail: "Eval ran plainto_tsquery (2/30); live retrieval now uses websearch_to_tsquery OR.",
          },
          {
            label: "Post-Eval Model Shift",
            detail: "Eval hit 18.8s avg on 3.8-flash; default moved to 3.5-flash-lite.",
          },
        ].map((note) => (
          <div
            key={note.label}
            data-frame=""
            className="flex flex-col justify-center rounded-xl border border-[var(--rule)] bg-[var(--surface-low)] px-4 py-3"
          >
            <div className="font-mono text-[10px] font-medium uppercase tracking-[0.06em] text-[var(--ink)]">
              {note.label}
            </div>
            <p className="mt-1 text-xs leading-relaxed text-[var(--soft)]">
              {note.detail}
            </p>
          </div>
        ))}
      </div>
    </section>
  );
}
