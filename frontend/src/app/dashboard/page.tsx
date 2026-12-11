import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { DashboardWorkspace } from "@/components/dashboard/DashboardWorkspace";
import { getServerSession } from "@/lib/session";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Candidate Studio",
  description:
    "Manage your resume, research PDFs, GitHub repositories, verified career insights, and recruiter analytics on ProofFolio.",
  robots: {
    index: false,
    follow: false,
  },
};

export default async function DashboardPage() {
  const session = await getServerSession();
  if (!session?.backendJwt) {
    redirect("/api/auth/signin?callbackUrl=/dashboard");
  }

  return <DashboardWorkspace username={session.user?.name ?? session.slug ?? "candidate"} />;
}
