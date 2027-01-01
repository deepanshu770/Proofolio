import { redirect } from "next/navigation";

import { BackendUnavailableView } from "@/components/BackendUnavailableView";
import {
  DashboardWorkspace,
  type DashboardTabId,
} from "@/components/dashboard/DashboardWorkspace";
import { checkBackendReachable } from "@/lib/backend";
import { getServerSession } from "@/lib/session";

export async function DashboardPageShell({
  initialTab = "profile",
  callbackPath = "/dashboard",
}: {
  initialTab?: DashboardTabId;
  callbackPath?: string;
}) {
  const [backendOnline, session] = await Promise.all([
    checkBackendReachable(),
    getServerSession(),
  ]);
  if (!backendOnline) {
    return <BackendUnavailableView currentPath={callbackPath} />;
  }
  if (!session?.backendJwt) {
    redirect(`/api/auth/signin?callbackUrl=${encodeURIComponent(callbackPath)}`);
  }

  return (
    <DashboardWorkspace
      username={session.user?.name ?? session.slug ?? "candidate"}
      initialTab={initialTab}
      isDevBypass={Boolean(session.isDevBypass)}
    />
  );
}
