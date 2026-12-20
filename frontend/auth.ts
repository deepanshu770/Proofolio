import NextAuth, { type DefaultSession } from "next-auth";
import GitHub from "next-auth/providers/github";
import { z } from "zod";

declare module "next-auth" {
  interface Session {
    candidateId?: string;
    slug?: string;
    backendJwt?: string;
    isDevBypass?: boolean;
    user: {
      candidateId?: string;
      slug?: string;
    } & DefaultSession["user"];
  }
}

const githubSyncResponseSchema = z.object({
  candidate_id: z.string().min(1),
  slug: z.string().min(1),
  access_jwt: z.string().min(1),
});

export function getBackendInternalUrl(): string {
  return (
    process.env.BACKEND_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000"
  ).replace(/\/+$/, "");
}

export const { handlers, auth, signIn, signOut } = NextAuth({
  trustHost: true,
  providers: [
    GitHub({
      clientId: process.env.AUTH_GITHUB_ID ?? "",
      clientSecret: process.env.AUTH_GITHUB_SECRET ?? "",
      issuer: "https://github.com/login/oauth",
      authorization: {
        params: {
          scope: "read:user user:email repo",
        },
      },
    }),
  ],
  session: {
    strategy: "jwt",
  },
  callbacks: {
    async jwt({ token, account, profile }) {
      if (account?.provider === "github" && account.access_token) {
        const internalSecret = process.env.INTERNAL_API_SECRET;
        if (!internalSecret) {
          throw new Error("INTERNAL_API_SECRET is not configured on the frontend server.");
        }

        const githubProfile = (profile ?? {}) as {
          id?: string | number;
          login?: string;
          email?: string | null;
        };

        const githubId = String(githubProfile.id ?? account.providerAccountId ?? "");
        const githubUsername = githubProfile.login || token.name || `gh-${githubId}`;

        if (!githubId) {
          throw new Error("GitHub OAuth profile did not include a user identifier.");
        }

        let response: Response;
        try {
          response = await fetch(`${getBackendInternalUrl()}/api/internal/auth/github-sync`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-Internal-Secret": internalSecret,
            },
            body: JSON.stringify({
              github_id: githubId,
              github_username: githubUsername,
              email: githubProfile.email ?? token.email ?? null,
              github_access_token: account.access_token,
            }),
            cache: "no-store",
            signal: AbortSignal.timeout(15000),
          });
        } catch (err) {
          console.error("Failed to reach backend github-sync endpoint:", err);
          throw new Error("Authentication service is temporarily unavailable.");
        }

        if (!response.ok) {
          const detail = await response.text().catch(() => "");
          console.error("Backend github-sync rejected OAuth sign-in:", response.status, detail);
          throw new Error(`Unable to complete GitHub sign-in (${response.status}).`);
        }

        const parsed = githubSyncResponseSchema.parse(await response.json());

        // Persist ONLY ProofFolio backend identifiers/JWT — never store GitHub access_token.
        token.candidateId = parsed.candidate_id;
        token.slug = parsed.slug;
        token.backendJwt = parsed.access_jwt;
      }

      return token;
    },
    async session({ session, token }) {
      const candidateId =
        typeof token.candidateId === "string" ? token.candidateId : undefined;
      const slug = typeof token.slug === "string" ? token.slug : undefined;
      const backendJwt =
        typeof token.backendJwt === "string" ? token.backendJwt : undefined;

      session.candidateId = candidateId;
      session.slug = slug;
      session.backendJwt = backendJwt;
      session.user.candidateId = candidateId;
      session.user.slug = slug;

      return session;
    },
  },
});
