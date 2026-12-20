import Link from "next/link";

export interface EditorialFooterProps {
  demoHref?: string;
  demoLabel?: string;
}

export function EditorialFooter({
  demoHref = "/demo",
  demoLabel = "Live demo",
}: EditorialFooterProps) {
  const footerLinks = [
    { href: demoHref, label: demoLabel },
    { href: "/dashboard", label: "Studio" },
  ];

  return (
    <footer data-section="" className="border-t border-[var(--rule)] bg-[var(--paper)]">
      <div className="editorial-wrap py-10 sm:py-12">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-1.5">
            <Link
              href="/"
              className="inline-block font-serif text-lg leading-none tracking-[-0.02em] text-[var(--ink)] transition-opacity hover:opacity-75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
            >
              ProofFolio
            </Link>
            <p className="max-w-md text-sm leading-relaxed text-[var(--soft)]">
              Citation-grounded portfolios backed by GitHub and resume proof.
            </p>
          </div>

          <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-6 gap-y-2">
            {footerLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="text-sm text-[var(--soft)] transition-colors hover:text-[var(--ink)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-ochre)]"
              >
                {link.label}
              </Link>
            ))}
          </nav>
        </div>

        <div className="mt-8 flex flex-col gap-2 border-t border-[var(--rule)] pt-6 text-xs text-[var(--quiet)] sm:flex-row sm:items-center sm:justify-between">
          <p className="font-mono tracking-[0.01em]">
            Strict tenant isolation &middot; Every claim cites verified evidence
          </p>
          <p>Zero-hallucination Hybrid RAG engine</p>
        </div>
      </div>
    </footer>
  );
}
