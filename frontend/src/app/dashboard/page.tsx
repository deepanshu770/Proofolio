import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { auth } from "@/auth";
import { DashboardWorkspace } from "@/components/dashboard/DashboardWorkspace";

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
  const session = await auth();
  if (!session?.backendJwt) {
    redirect("/api/auth/signin?callbackUrl=/dashboard");
  }

  return <DashboardWorkspace username={session.user?.name ?? session.slug ?? "candidate"} />;
}
