import type { Metadata } from "next";

import { DashboardPageShell } from "@/components/dashboard/DashboardPageShell";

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
  return <DashboardPageShell initialTab="profile" callbackPath="/dashboard" />;
}
