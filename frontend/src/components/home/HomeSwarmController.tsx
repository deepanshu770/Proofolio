"use client";

import type { ReactNode } from "react";
import { useEffect, useRef } from "react";
import { ShieldCheck } from "lucide-react";

import "./swarm-reveal.css";

interface HomeSwarmControllerProps {
  children: ReactNode;
}

export function HomeSwarmController({ children }: HomeSwarmControllerProps) {
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    let cancelled = false;
    let cleanup: (() => void) | undefined;

    void import("@/lib/swarm-reveal").then(({ initSwarmReveal }) => {
      if (cancelled || !rootRef.current) return;
      cleanup = initSwarmReveal(rootRef.current);
    });

    return () => {
      cancelled = true;
      cleanup?.();
    };
  }, []);

  return (
    <div ref={rootRef} className="relative">
      <div
        data-splash-emblem=""
        aria-hidden="true"
        className="splash-emblem"
      >
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[var(--accent-gold)] text-[#1a1a18]">
          <ShieldCheck className="h-3.5 w-3.5" strokeWidth={2.2} />
        </span>
        <span>ProofFolio</span>
      </div>
      {children}
    </div>
  );
}
