import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { EditorialFooter } from "@/components/EditorialFooter";
import { PortfolioContent } from "@/components/PortfolioContent";
import { RecruiterPortfolioWorkspace } from "@/components/RecruiterPortfolioWorkspace";
import type { PublicPortfolioResponse } from "@/lib/types";

export const dynamic = "force-dynamic";

function getBackendInternalUrl(): string {
  return (
    process.env.BACKEND_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000"
  ).replace(/\/+$/, "");
}

async function fetchPublicPortfolio(slug: string): Promise<PublicPortfolioResponse | null> {
  const response = await fetch(
    `${getBackendInternalUrl()}/api/public/u/${encodeURIComponent(slug)}`,
    { cache: "no-store", signal: AbortSignal.timeout(10000) },
  );

  if (response.status === 404) {
    return null;
  }

  if (!response.ok) {
    throw new Error(`Unable to load portfolio (${response.status}).`);
  }

  return (await response.json()) as PublicPortfolioResponse;
}

export async function generateMetadata(props: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await props.params;
  try {
    const portfolio = await fetchPublicPortfolio(slug);
    if (!portfolio) {
      return {
        title: "Portfolio Not Found",
        robots: { index: false, follow: false },
      };
    }

    const name = portfolio.profile_json?.full_name || portfolio.github_username || slug;
    const headline = portfolio.profile_json?.headline;
    const title = headline ? `${name} — ${headline}` : `${name} — Verified Engineering Portfolio`;
    const description =
      portfolio.profile_json?.summary?.slice(0, 200) ||
      `Explore ${name}'s citation-grounded engineering portfolio, GitHub evidence, and AI Q&A on ProofFolio.`;

    return {
      title,
      description,
      openGraph: {
        type: "profile",
        title: `${title} | ProofFolio`,
        description,
        url: `/u/${encodeURIComponent(slug)}`,
      },
      twitter: {
        card: "summary",
        title: `${title} | ProofFolio`,
        description,
      },
    };
  } catch {
    return {
      title: `${slug} — Engineering Portfolio`,
    };
  }
}

export default async function PublicPortfolioPage(props: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await props.params;
  const portfolio = await fetchPublicPortfolio(slug);
  if (!portfolio) {
    notFound();
  }

  return (
    <RecruiterPortfolioWorkspace
      portfolio={portfolio}
      portfolioContent={<PortfolioContent portfolio={portfolio} />}
      footer={<EditorialFooter />}
    />
  );
}
