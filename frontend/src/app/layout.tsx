import type { Metadata } from "next";
import type { ReactNode } from "react";

import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-sans/700.css";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/500.css";
import "@fontsource/jetbrains-mono/600.css";

import "./globals.css";

function resolveMetadataBase(): URL {
  const raw =
    process.env.NEXT_PUBLIC_API_URL ||
    process.env.AUTH_URL ||
    "http://localhost:3000";
  try {
    return new URL(raw);
  } catch {
    return new URL("http://localhost:3000");
  }
}

const SITE_TITLE = "ProofFolio — Citation-Grounded AI Engineering Portfolios";
const SITE_DESCRIPTION =
  "AI-verified engineering portfolio platform with citation-grounded Hybrid RAG Q&A, GitHub proof indexing, and evidence-backed job description fit analysis.";

export const metadata: Metadata = {
  metadataBase: resolveMetadataBase(),
  applicationName: "ProofFolio",
  title: {
    default: SITE_TITLE,
    template: "%s | ProofFolio",
  },
  description: SITE_DESCRIPTION,
  keywords: [
    "ProofFolio",
    "AI Engineering Portfolio",
    "Citation-Grounded RAG",
    "Hybrid RAG",
    "Job Description Fit",
    "GitHub Evidence",
    "Software Engineer Portfolio",
  ],
  authors: [{ name: "ProofFolio" }],
  creator: "ProofFolio",
  openGraph: {
    type: "website",
    siteName: "ProofFolio",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    url: "/",
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
  },
  robots: {
    index: true,
    follow: true,
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-ledger-canvas font-sans text-ledger-ink antialiased selection:bg-ledger-gold selection:text-ledger-ink">
        {children}
      </body>
    </html>
  );
}
