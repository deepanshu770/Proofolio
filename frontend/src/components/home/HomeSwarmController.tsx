"use client";

import type { ReactNode } from "react";
import { useLayoutEffect, useRef } from "react";
import { ShieldCheck } from "lucide-react";

import { initSwarmReveal } from "@/lib/swarm-reveal";
import "./swarm-reveal.css";

interface HomeSwarmControllerProps {
  children: ReactNode;
}

export function HomeSwarmController({ children }: HomeSwarmControllerProps) {
  const rootRef = useRef<HTMLDivElement | null>(null);

  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      document.documentElement.classList.remove("is-preparing");
      return;
    }

    const cleanup = initSwarmReveal(root);

    return () => {
      cleanup();
      document.documentElement.classList.remove("is-preparing");
    };
  }, []);

  return (
    <div ref={rootRef} data-swarm-root="" className="relative">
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
