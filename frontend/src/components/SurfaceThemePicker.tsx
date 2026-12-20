"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Check, ChevronDown } from "lucide-react";

import {
  applyReadingSurface,
  getReadingSurface,
  isValidReadingSurfaceId,
  READING_SURFACES,
  SURFACE_CHANGE_EVENT,
  type ReadingSurfaceId,
} from "@/lib/themes";

function subscribeSurface(callback: () => void): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }
  window.addEventListener(SURFACE_CHANGE_EVENT, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(SURFACE_CHANGE_EVENT, callback);
    window.removeEventListener("storage", callback);
  };
}

function getSurfaceSnapshot(): ReadingSurfaceId {
  if (typeof document === "undefined") {
    return "daylight";
  }
  const attr = document.documentElement.dataset.surface;
  return isValidReadingSurfaceId(attr) ? attr : "daylight";
}

function getServerSurfaceSnapshot(): ReadingSurfaceId {
  return "daylight";
}

export function SurfaceThemePicker() {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const activeId = useSyncExternalStore(
    subscribeSurface,
    getSurfaceSnapshot,
    getServerSurfaceSnapshot,
  );
  const activeSurface = getReadingSurface(activeId);

  useEffect(() => {
    if (!open) return;

    function handlePointerDown(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label="Choose reading surface theme"
        title={`Reading surface: ${activeSurface.name}`}
        className="inline-flex h-8 items-center gap-2 rounded-full border border-[var(--rule)] bg-[var(--surface-low)] px-2.5 text-xs font-medium text-[var(--ink)] transition-colors hover:border-[var(--accent-ochre)] hover:bg-[var(--card)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
      >
        <span
          aria-hidden="true"
          className="flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full border"
          style={{
            backgroundColor: activeSurface.paper,
            borderColor: activeSurface.rule,
          }}
        >
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{ backgroundColor: activeSurface.accent }}
          />
        </span>
        <span className="hidden sm:inline">{activeSurface.name}</span>
        <ChevronDown
          className={`h-3.5 w-3.5 text-[var(--soft)] transition-transform ${
            open ? "rotate-180" : ""
          }`}
          aria-hidden="true"
        />
      </button>

      {open ? (
        <div
          role="listbox"
          aria-label="Daylight and late-night reading surfaces"
          className="absolute right-0 z-50 mt-2 w-64 rounded-2xl border border-[var(--rule)] bg-[var(--card)] p-1.5 shadow-lg"
        >
          <div className="px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-[0.08em] text-[var(--quiet)]">
            Reading Surface
          </div>
          <div className="space-y-1">
            {READING_SURFACES.map((surface) => {
              const selected = surface.id === activeSurface.id;
              return (
                <button
                  key={surface.id}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  onClick={() => {
                    applyReadingSurface(surface.id);
                    setOpen(false);
                  }}
                  className={`flex w-full items-center justify-between gap-2.5 rounded-xl px-2.5 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                    selected
                      ? "bg-[var(--surface-mid)] text-[var(--ink)]"
                      : "text-[var(--soft)] hover:bg-[var(--surface-low)] hover:text-[var(--ink)]"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <span
                      aria-hidden="true"
                      className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border"
                      style={{
                        backgroundColor: surface.paper,
                        borderColor: surface.rule,
                      }}
                    >
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: surface.accent }}
                      />
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-xs font-medium text-[var(--ink)]">
                        {surface.name}
                      </span>
                      <span className="block font-mono text-[10px] uppercase text-[var(--quiet)]">
                        {surface.siteTheme === "day" ? "Daylight" : "Late-night"}
                      </span>
                    </span>
                  </span>
                  {selected ? (
                    <Check
                      className="h-3.5 w-3.5 shrink-0 text-[var(--verified-ink)]"
                      aria-hidden="true"
                    />
                  ) : null}
                </button>
              );
            })}
          </div>
        </div>
      ) : null}
    </div>
  );
}
