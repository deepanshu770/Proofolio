export const CREATOR_DEMO_SLUG = "deepanshu770";

export interface HomeDemoConfig {
  isCreatorLiveDemo: boolean;
  href: string;
  navLabel: string;
  ctaLabel: string;
  slugLabel: string | null;
  footerLabel: string;
}

/**
 * Determine whether the frontend is running in a deployed production environment.
 * Local `next build` / `docker-compose.yml` sets `NODE_ENV=production` inside the
 * container, so explicit `ENVIRONMENT` and localhost/dev-bypass checks prevent
 * treating local Docker runs as production.
 */
export function isProductionEnvironment(): boolean {
  const appEnv = process.env.ENVIRONMENT?.trim().toLowerCase();
  if (appEnv === "production") {
    return true;
  }
  if (appEnv && appEnv !== "production") {
    return false;
  }

  if (process.env.NODE_ENV !== "production") {
    return false;
  }
  if (process.env.DEV_AUTH_BYPASS === "true") {
    return false;
  }

  const appUrl = (process.env.AUTH_URL || process.env.NEXT_PUBLIC_API_URL || "").trim();
  if (!appUrl || appUrl.includes("localhost") || appUrl.includes("127.0.0.1")) {
    return false;
  }

  return true;
}

export function getHomeDemoConfig(): HomeDemoConfig {
  if (isProductionEnvironment()) {
    return {
      isCreatorLiveDemo: true,
      href: `/u/${CREATOR_DEMO_SLUG}`,
      navLabel: "Live Demo",
      ctaLabel: "Live Demo: Creator's Resume",
      slugLabel: `u/${CREATOR_DEMO_SLUG}`,
      footerLabel: `Live demo (u/${CREATOR_DEMO_SLUG})`,
    };
  }

  return {
    isCreatorLiveDemo: false,
    href: "/demo",
    navLabel: "Sample Portfolio",
    ctaLabel: "Explore Sample Portfolio",
    slugLabel: null,
    footerLabel: "Live demo",
  };
}
