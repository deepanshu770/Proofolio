import type { Session } from "next-auth";
import { z } from "zod";

import { auth, getBackendInternalUrl } from "@/auth";

const devBypassResponseSchema = z.object({
  candidate_id: z.string().min(1),
  slug: z.string().min(1),
  access_jwt: z.string().min(1),
});

export function isDevAuthBypassEnabled(): boolean {
  const env = (process.env.ENVIRONMENT || "local").trim().toLowerCase();
  return process.env.DEV_AUTH_BYPASS === "true" && (env === "local" || env === "development");
}

/**
 * Resolve the active server session from Auth.js, or fall back to the backend
 * dev-bypass endpoint when DEV_AUTH_BYPASS is enabled outside production.
 */
export async function getServerSession(): Promise<Session | null> {
  const bypassEnabled = isDevAuthBypassEnabled();

  try {
    const session = await auth();
    if (session?.backendJwt) {
      return session;
    }
  } catch (err) {
    if (!bypassEnabled) {
      throw err;
    }
    console.warn("Auth.js session lookup failed while DEV_AUTH_BYPASS is enabled:", err);
  }

  if (!bypassEnabled) {
    return null;
  }

  const internalSecret = process.env.INTERNAL_API_SECRET;
  if (!internalSecret) {
    console.warn("DEV_AUTH_BYPASS is enabled, but INTERNAL_API_SECRET is missing.");
    return null;
  }

  try {
    const response = await fetch(`${getBackendInternalUrl()}/api/internal/auth/dev-bypass`, {
      method: "POST",
      headers: {
        "X-Internal-Secret": internalSecret,
      },
      cache: "no-store",
    });

    if (!response.ok) {
      console.warn(`Dev auth bypass failed (${response.status}).`);
      return null;
    }

    const parsed = devBypassResponseSchema.parse(await response.json());
    return {
      candidateId: parsed.candidate_id,
      slug: parsed.slug,
      backendJwt: parsed.access_jwt,
      isDevBypass: true,
      expires: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
      user: {
        name: "Dev Candidate",
        email: "dev@prooffolio.local",
        candidateId: parsed.candidate_id,
        slug: parsed.slug,
      },
    };
  } catch (err) {
    console.warn("Unable to reach backend dev auth bypass endpoint:", err);
    return null;
  }
}
