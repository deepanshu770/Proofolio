import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Interactive Demo",
  description:
    "Explore a live sample engineering portfolio on ProofFolio with inline source citations, GitHub evidence, and architectural whitepapers.",
};

export default function DemoLayout({ children }: { children: ReactNode }) {
  return children;
}
