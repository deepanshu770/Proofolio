import type { Metadata } from "next";
import type { ReactNode } from "react";

import "@fontsource-variable/newsreader/wght.css";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "@fontsource/jetbrains-mono/latin-500.css";
import "@fontsource/jetbrains-mono/latin-600.css";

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

const THEME_INIT_SCRIPT = `(function(){try{var colors={"daylight":"#f7f6f1","ledger":"#f0ece1","night-flight":"#111317","obsidian":"#000000"};var sf=localStorage.getItem("prooffolio-surface");var st=localStorage.getItem("prooffolio-theme");var prefersDark=window.matchMedia("(prefers-color-scheme: dark)").matches;var validSf=sf==="daylight"||sf==="ledger"||sf==="night-flight"||sf==="obsidian"?sf:null;var t=validSf?(validSf==="night-flight"||validSf==="obsidian"?"night":"day"):(st==="night"||st==="day"?st:(prefersDark?"night":"day"));var finalSf=validSf||(t==="night"?"obsidian":"daylight");document.documentElement.dataset.theme=t;document.documentElement.dataset.surface=finalSf;var m=document.querySelector('meta[name="theme-color"]');if(m){m.setAttribute("content",colors[finalSf]||"#f7f6f1");}var reduced=window.matchMedia("(prefers-reduced-motion: reduce)").matches;document.documentElement.dataset.reducedMotion=reduced?"true":"false";if(!reduced&&window.location.pathname==="/"){document.documentElement.classList.add("is-preparing");window.setTimeout(function(){document.documentElement.classList.remove("is-preparing");},1500);}}catch(e){document.documentElement.dataset.theme="day";document.documentElement.dataset.surface="daylight";document.documentElement.classList.remove("is-preparing");}})();`;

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
    <html lang="en" suppressHydrationWarning>
      <head>
        <meta name="theme-color" content="#f7f6f1" />
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="min-h-screen bg-[var(--paper)] font-sans text-[var(--ink)] antialiased selection:bg-[var(--accent-gold)] selection:text-[#1a1a18]">
        {children}
      </body>
    </html>
  );
}
