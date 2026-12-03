import { redirect } from "next/navigation";

import { auth } from "@/auth";
import { DashboardWorkspace } from "@/components/dashboard/DashboardWorkspace";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  const session = await auth();
  if (!session?.backendJwt) {
    redirect("/api/auth/signin?callbackUrl=/dashboard");
  }

  return <DashboardWorkspace username={session.user?.name ?? session.slug ?? "candidate"} />;
}
