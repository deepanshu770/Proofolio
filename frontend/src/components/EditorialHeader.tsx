"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";

import { SurfaceThemePicker } from "./SurfaceThemePicker";
import { ThemeToggle } from "./ThemeToggle";

export interface EditorialNavLink {
  href: string;
  label: string;
  active?: boolean;
}

export interface EditorialHeaderProps {
  breadcrumb?: ReactNode;
  centerSlot?: ReactNode;
  navLinks?: EditorialNavLink[];
  rightSlot?: ReactNode;
  subBar?: ReactNode;
  maxWidth?: "editorial" | "workspace";
  themeControl?: "toggle" | "surfaces";
}

export function EditorialHeader({
  breadcrumb,
  centerSlot,
  navLinks,
  rightSlot,
  subBar,
  maxWidth = "editorial",
  themeControl = "toggle",
}: EditorialHeaderProps) {
  const [hidden, setHidden] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const lastScrollYRef = useRef(0);

  useEffect(() => {
    lastScrollYRef.current = window.scrollY;
    let ticking = false;

    const updateHeader = () => {
      const currentY = window.scrollY;
      const previousY = lastScrollYRef.current;
      const delta = currentY - previousY;

      setScrolled(currentY > 12);

      if (currentY <= 72) {
        setHidden(false);
      } else if (delta > 6) {
        setHidden(true);
      } else if (delta < -6) {
        setHidden(false);
      }

      lastScrollYRef.current = currentY;
      ticking = false;
    };

    const handleScroll = () => {
      if (!ticking) {
        ticking = true;
        window.requestAnimationFrame(updateHeader);
      }
    };

    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  const containerClass =
    maxWidth === "workspace"
      ? "mx-auto w-full max-w-7xl px-4 sm:px-6"
      : "editorial-wrap w-full";

  const surfaceClass = scrolled
    ? "bg-[color-mix(in_srgb,var(--paper)_82%,transparent)] backdrop-blur-md border-b border-[var(--rule)]"
    : "bg-[color-mix(in_srgb,var(--paper)_92%,transparent)] border-b border-[var(--rule)]";

  return (
    <header
      data-section=""
      onFocusCapture={() => setHidden(false)}
      className={`sticky top-0 z-30 w-full transition-transform duration-300 ease-out will-change-transform ${
        hidden ? "-translate-y-full" : "translate-y-0"
      } ${surfaceClass}`}
    >
      <div className={`${containerClass} flex h-14 items-center justify-between gap-4`}>
        <div className="flex min-w-0 items-center gap-3">
          <Link
            href="/"
            className="shrink-0 font-serif text-xl leading-none tracking-[-0.02em] text-[var(--ink)] transition-opacity hover:opacity-75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
          >
            ProofFolio
          </Link>
          {breadcrumb ? (
            <div className="flex min-w-0 items-center gap-2 text-sm text-[var(--soft)]">
              <span className="h-3.5 w-px shrink-0 bg-[var(--rule)]" aria-hidden="true" />
              <div className="truncate">{breadcrumb}</div>
            </div>
          ) : null}
        </div>

        {centerSlot ? (
          <div className="hidden min-w-0 items-center justify-center md:flex">{centerSlot}</div>
        ) : null}

        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          {navLinks && navLinks.length > 0 ? (
            <nav aria-label="Primary" className="hidden items-center gap-1 sm:flex">
              {navLinks.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={item.active ? "page" : undefined}
                  className={`rounded-full px-3 py-1.5 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)] ${
                    item.active
                      ? "bg-[var(--surface-low)] font-medium text-[var(--ink)]"
                      : "text-[var(--soft)] hover:text-[var(--ink)]"
                  }`}
                >
                  {item.label}
                </Link>
              ))}
            </nav>
          ) : null}

          <span className="h-4 w-px shrink-0 bg-[var(--rule)]" aria-hidden="true" />

          {themeControl === "surfaces" ? <SurfaceThemePicker /> : <ThemeToggle />}

          {rightSlot ? <div className="flex items-center gap-2">{rightSlot}</div> : null}
        </div>
      </div>

      {subBar ? (
        <div className="border-t border-[var(--rule)]">
          <div className={containerClass}>{subBar}</div>
        </div>
      ) : null}
    </header>
  );
}
