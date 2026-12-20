import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DashboardPageShell } from "@/components/dashboard/DashboardPageShell";
import type { DashboardTabId } from "@/components/dashboard/DashboardWorkspace";

export const dynamic = "force-dynamic";

const TAB_META: Record<DashboardTabId, { title: string }> = {
  profile: { title: "Profile & Publish — Candidate Studio" },
  sources: { title: "Knowledge Sources — Candidate Studio" },
  insights: { title: "Career Insights — Candidate Studio" },
  sandbox: { title: "Sandbox & Analytics — Candidate Studio" },
};

function isDashboardTabId(value: string): value is DashboardTabId {
  return value === "profile" || value === "sources" || value === "insights" || value === "sandbox";
}

export async function generateMetadata(props: {
  params: Promise<{ tab: string }>;
}): Promise<Metadata> {
  const { tab } = await props.params;
  if (!isDashboardTabId(tab)) {
    return { title: "Not Found", robots: { index: false, follow: false } };
  }
  return {
    title: TAB_META[tab].title,
    robots: { index: false, follow: false },
  };
}

export default async function DashboardTabPage(props: {
  params: Promise<{ tab: string }>;
}) {
  const { tab } = await props.params;
  if (!isDashboardTabId(tab)) {
    notFound();
  }

  return <DashboardPageShell initialTab={tab} callbackPath={`/dashboard/${tab}`} />;
}
