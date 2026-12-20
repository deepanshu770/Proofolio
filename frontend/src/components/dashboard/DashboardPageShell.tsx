import { redirect } from "next/navigation";

import {
  DashboardWorkspace,
  type DashboardTabId,
} from "@/components/dashboard/DashboardWorkspace";
import { getServerSession } from "@/lib/session";

export async function DashboardPageShell({
  initialTab = "profile",
  callbackPath = "/dashboard",
}: {
  initialTab?: DashboardTabId;
  callbackPath?: string;
}) {
  const session = await getServerSession();
  if (!session?.backendJwt) {
    redirect(`/api/auth/signin?callbackUrl=${encodeURIComponent(callbackPath)}`);
  }

  return (
    <DashboardWorkspace
      username={session.user?.name ?? session.slug ?? "candidate"}
      initialTab={initialTab}
    />
  );
}
