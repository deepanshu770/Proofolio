"use client";

import { Moon, Sun } from "lucide-react";

import { applyReadingSurface } from "@/lib/themes";

export function ThemeToggle() {
  function handleToggle() {
    const root = document.documentElement;
    const current = root.dataset.theme === "night" ? "night" : "day";
    applyReadingSurface(current === "night" ? "daylight" : "obsidian");
  }

  return (
    <button
      type="button"
      data-frame=""
      onClick={handleToggle}
      aria-label="Toggle color theme"
      title="Toggle day / night theme"
      className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-transparent text-[var(--soft)] transition-colors hover:border-[var(--rule)] hover:bg-[var(--surface-low)] hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
    >
      <span className="theme-icon-moon items-center justify-center" aria-hidden="true">
        <Moon className="h-4 w-4" strokeWidth={1.75} />
      </span>
      <span className="theme-icon-sun items-center justify-center" aria-hidden="true">
        <Sun className="h-4 w-4" strokeWidth={1.75} />
      </span>
    </button>
  );
}
