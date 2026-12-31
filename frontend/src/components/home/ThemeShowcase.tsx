"use client";

import { useEffect, useRef, useState } from "react";
import { Check, CheckCircle2, Sparkles } from "lucide-react";

import {
  applyReadingSurface,
  READING_SURFACES,
  type ReadingSurfaceId,
} from "@/lib/themes";

export function ThemeShowcase() {
  const sectionRef = useRef<HTMLElement | null>(null);
  const [selectedId, setSelectedId] = useState<ReadingSurfaceId>(READING_SURFACES[0].id);
  const [userPaused, setUserPaused] = useState(false);
  const [inView, setInView] = useState(false);
  const [appliedSurface, setAppliedSurface] = useState<ReadingSurfaceId | null>(null);

  const activePreset =
    READING_SURFACES.find((p) => p.id === selectedId) ?? READING_SURFACES[0];

  useEffect(() => {
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        setInView(Boolean(entries[0]?.isIntersecting));
      },
      { threshold: 0.25 },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!inView || userPaused) return;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;

    const timer = window.setInterval(() => {
      setSelectedId((prev) => {
        const idx = READING_SURFACES.findIndex((p) => p.id === prev);
        return READING_SURFACES[(idx + 1) % READING_SURFACES.length].id;
      });
    }, 4200);

    return () => window.clearInterval(timer);
  }, [inView, userPaused]);

  function handleSelect(id: ReadingSurfaceId) {
    setUserPaused(true);
    setSelectedId(id);
  }

  function handleApplySurface(surfaceId: ReadingSurfaceId) {
    applyReadingSurface(surfaceId);
    setAppliedSurface(surfaceId);
  }

  return (
    <section
      ref={sectionRef}
      data-section=""
      aria-label="Day and Night editorial theme showcase"
      className="editorial-wrap py-10 sm:py-12"
    >
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-[var(--quiet)]">
            Reading Surfaces
          </p>
          <h2 className="editorial-serif mt-2 text-3xl text-[var(--ink)] sm:text-4xl">
            Built for daylight and late-night review.
          </h2>
        </div>
        <button
          type="button"
          data-frame=""
          onClick={() => handleApplySurface(activePreset.id)}
          className="btn-pill-line self-start px-4 py-2 text-xs sm:self-auto"
        >
          {appliedSurface === activePreset.id ? (
            <span data-instant="" className="inline-flex items-center gap-2">
              <Check className="h-3.5 w-3.5 text-[var(--verified-ink)]" />
              Applied {activePreset.name}
            </span>
          ) : (
            <span data-instant="" className="inline-flex items-center gap-2">
              <Sparkles className="h-3.5 w-3.5" />
              Apply {activePreset.name}
            </span>
          )}
        </button>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[320px_1fr] lg:items-stretch">
        {/* Left Preset Selector */}
        <div
          className="flex flex-col justify-between gap-2"
          role="radiogroup"
          aria-label="Portfolio theme presets"
        >
          {READING_SURFACES.map((preset) => {
            const active = preset.id === activePreset.id;
            return (
              <button
                key={preset.id}
                type="button"
                data-frame=""
                role="radio"
                aria-checked={active}
                onClick={() => handleSelect(preset.id)}
                className={`flex items-start gap-3 rounded-xl border p-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                  active
                    ? "border-[var(--ink)] bg-[var(--card)]"
                    : "border-[var(--rule)] bg-transparent hover:bg-[var(--surface-low)]"
                }`}
              >
                <span
                  aria-hidden="true"
                  className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border"
                  style={{
                    backgroundColor: preset.paper,
                    borderColor: preset.rule,
                  }}
                >
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: preset.accent }}
                  />
                </span>
                <span className="min-w-0">
                  <span className="flex items-center gap-2 text-sm font-medium text-[var(--ink)]">
                    {preset.name}
                    <span className="rounded bg-[var(--surface-mid)] px-1.5 py-0.5 font-mono text-[9px] uppercase text-[var(--quiet)]">
                      {preset.siteTheme}
                    </span>
                  </span>
                  <span className="mt-1 block text-xs leading-relaxed text-[var(--soft)]">
                    {preset.description}
                  </span>
                </span>
              </button>
            );
          })}
        </div>

        {/* Right Live Miniature Preview */}
        <div
          data-frame=""
          className="flex flex-col justify-between rounded-2xl border p-5 transition-colors duration-300 sm:p-6"
          style={{
            backgroundColor: activePreset.paper,
            borderColor: activePreset.rule,
            color: activePreset.ink,
          }}
        >
          <div
            className="flex flex-wrap items-center justify-between gap-2 border-b pb-4"
            style={{ borderColor: activePreset.rule }}
          >
            <div>
              <div className="editorial-serif text-2xl leading-tight">
                Deepanshu Saini
              </div>
              <div className="text-xs" style={{ color: activePreset.soft }}>
                Software Engineer &amp; MCA Student • @deepanshu770
              </div>
            </div>
            <span
              className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-mono text-[10px] font-medium"
              style={{
                backgroundColor: activePreset.verifiedBg,
                color: activePreset.verifiedInk,
              }}
            >
              <CheckCircle2 className="h-3 w-3" />
              26 Indexed Chunks
            </span>
          </div>

          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <div
              data-frame=""
              className="rounded-xl border p-4 transition-colors duration-300"
              style={{
                backgroundColor: activePreset.card,
                borderColor: activePreset.rule,
              }}
            >
              <div
                className="font-mono text-[10px] uppercase tracking-wider"
                style={{ color: activePreset.soft }}
              >
                Retrieval Config
              </div>
              <div className="mt-2 text-sm font-medium">Weighted Hybrid RRF</div>
              <p
                className="mt-1.5 text-xs leading-relaxed"
                style={{ color: activePreset.soft }}
              >
                0.65 cosine / 0.35 websearch FTS, k=60, 0.38 gate, top-5 chunks.
              </p>
            </div>

            <div
              data-frame=""
              className="rounded-xl border border-l-4 p-4 transition-colors duration-300"
              style={{
                backgroundColor: activePreset.card,
                borderColor: activePreset.rule,
                borderLeftColor: activePreset.accent,
              }}
            >
              <div className="flex items-center justify-between">
                <span
                  className="font-mono text-[10px] uppercase tracking-wider"
                  style={{ color: activePreset.soft }}
                >
                  Citation Excerpt
                </span>
                <span
                  className="rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                  style={{
                    backgroundColor: activePreset.accent,
                    color: activePreset.accentInk,
                  }}
                >
                  [C1]
                </span>
              </div>
              <blockquote className="mt-2 text-xs leading-relaxed">
                “Provisioned AWS (us-east-2) infrastructure via Terraform and GitHub Actions CI/CD.”
              </blockquote>
            </div>
          </div>

          <div
            data-instant=""
            className="mt-5 flex flex-wrap items-center justify-between gap-2 border-t pt-4 font-mono text-[10px]"
            style={{ borderColor: activePreset.rule, color: activePreset.soft }}
          >
            <span>Palette: {activePreset.name}</span>
            <span>
              {activePreset.paper} • {activePreset.ink} • {activePreset.accent}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
