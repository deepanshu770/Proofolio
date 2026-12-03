import { notFound } from "next/navigation";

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

export default async function PublicPortfolioPage(props: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await props.params;
  const response = await fetch(
    `${getBackendInternalUrl()}/api/public/u/${encodeURIComponent(slug)}`,
    { cache: "no-store" },
  );

  if (response.status === 404) {
    notFound();
  }

  if (!response.ok) {
    throw new Error(`Unable to load portfolio (${response.status}).`);
  }

  const portfolio = (await response.json()) as PublicPortfolioResponse;
  return <RecruiterPortfolioWorkspace portfolio={portfolio} />;
}
